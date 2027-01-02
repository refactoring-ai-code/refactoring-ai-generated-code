"""Fail-closed prerequisite verification using policy checked out from trusted base."""
import argparse
import base64
import json
import re
import math
from datetime import date
from pathlib import Path
from urllib.parse import urlparse
from github_api import GitHub
from repository_identity import current_repository, effective_plan

class Rejected(Exception):
    pass

def require(value, message):
    if not value:
        raise Rejected(message)

def validate_record(task, record):
    require(isinstance(record, dict), f"#{task['issue_number']} missing trusted acceptance record")
    evidence = record.get('evidence')
    require(isinstance(evidence, list) and evidence and all(
        isinstance(u, str) and urlparse(u).scheme == 'https' and urlparse(u).netloc
        and not urlparse(u).username and not urlparse(u).password for u in evidence), 'Missing HTTPS evidence')
    require(type(record.get('pr')) is int and record['pr'] > 0, 'Missing acceptance PR number')

def validate_completion(ids, rotation, accepted):
    """Validate the final registry locally. Live prerequisite checks stay in verify_acceptance."""
    for key in ('active_task_plan_id', 'active_owner', 'next_owner_if_accepted'):
        require(key in rotation and rotation[key] is None, f'Completed plan requires null {key}')
    final = rotation.get('last_confirmed_task_id')
    require(final == 'F15-HANDIN' and final in ids and ids[final]['issue_number'] == 37,
            'Final confirmation must identify F15-HANDIN #37')
    if accepted is None:
        # Standalone plan tools read the ledger alongside their own trusted checkout.
        path = Path(__file__).resolve().parents[2] / '.github/acceptance.json'
        accepted = json.loads(path.read_text(encoding='utf-8'))['accepted']
    require(isinstance(accepted, dict)
            and set(accepted) == {str(t['issue_number']) for t in ids.values()},
            'Completion requires exactly one acceptance per task')
    for task in ids.values():
        record = accepted[str(task['issue_number'])]
        validate_record(task, record)
        for key in ('head_sha', 'ci_sha'):
            sha = record.get(key)
            require(isinstance(sha, str) and re.fullmatch(r'[0-9a-f]{40}', sha),
                    f"Invalid {key} for #{task['issue_number']}")
    require(len({r['pr'] for r in accepted.values()}) == len(ids),
            'Completed tasks must have distinct task PRs')
    last = accepted[str(ids[final]['issue_number'])]
    require(rotation.get('last_confirmed_commit') == last['ci_sha'], 'Final merge mismatch')
    require(rotation.get('last_accepted_handoff_key') == f"{final}:{last['head_sha']}",
            'Final handoff key mismatch')

def validate_plan(plan, accepted=None):
    tasks = plan['tasks']
    ids = {t['plan_id']: t for t in tasks}
    require(len(ids) == len(tasks), 'Duplicate Plan ID')
    require(len({t['issue_number'] for t in tasks}) == len(tasks), 'Duplicate issue')
    visiting, done = set(), set()
    def visit(key):
        require(key in ids, 'Unknown prerequisite ' + key)
        require(key not in visiting, 'Dependency cycle at ' + key)
        if key in done:
            return
        visiting.add(key)
        for dep in ids[key]['dependencies']:
            require(dep in ids, 'Unknown prerequisite ' + dep)
            require(not (ids[key]['priority'] == 'P0' and ids[dep]['priority'] == 'P1'),
                    'P1 must not block P0')
            visit(dep)
        visiting.remove(key)
        done.add(key)
    rotation = plan.get('sequential_execution', {})
    sequence = rotation.get('team_sequence', [])
    require(sequence == ['cakarburkayy', 'caferkilinc', 'Yaman-A-E',
                         'ismail-cevik', 'tahaugurtoyran'],
            'Invalid or altered five-member rotation')
    require(set(sequence) == set(plan['team']),
            'Unknown team member in rotation')
    require(type(rotation.get('rotation_index')) is int and rotation['rotation_index'] in range(len(sequence)),
            'Invalid rotation index')
    if tasks and all(t.get('actual_status') == 'VERIFIED_COMPLETE' for t in tasks):
        validate_completion(ids, rotation, accepted)
    else:
        require(rotation.get('active_owner') == sequence[rotation['rotation_index']],
                'Active owner disagrees with rotation index')
        require(rotation.get('active_task_plan_id') in ids,
                'Active task is not in trusted registry')
        require(rotation.get('next_owner_if_accepted') ==
                sequence[(rotation['rotation_index'] + 1) % len(sequence)],
                'Next owner disagrees with rotation')
    require(rotation.get('handoff_confirmed') is False,
            'Handoff cannot be pre-confirmed by task registry')
    require(not any(k in t for t in tasks for k in ('owner', 'support', 'reviewer')),
            'Static developer assignments are forbidden')
    for task in tasks:
        require(type(task['issue_number']) is int and task['issue_number'] > 0, 'Invalid issue number')
        require(task['priority'] in ('P0', 'P1'), 'Unknown priority')
        require(task['kind'] in ('code', 'research', 'documentation'), 'Unknown task kind')
        require(date.fromisoformat(task['start']) <= date.fromisoformat(task['target'])
                < date.fromisoformat(plan['deadline']), 'Invalid dates')
        require(all(type(task[k]) in (int, float) and math.isfinite(task[k]) and task[k] > 0
                    for k in ('effort_min', 'estimated_effort', 'effort_max')), 'Invalid estimate')
        require(task['effort_min'] <= task['estimated_effort'] <= task['effort_max'], 'Invalid estimate')
        require(task['allowed_paths'] and task['required_checks'], 'Missing scope/check policy')
        visit(task['plan_id'])
        require(len(set(task['dependencies'])) == len(task['dependencies']), 'Duplicate prerequisite')
        require(task['dependency_issues'] == [ids[d]['issue_number'] for d in task['dependencies']],
                'Plan IDs and native issue prerequisites disagree')
        require(any(e['id'] == task['work_package'] and e['number'] == task['parent_issue']
                    for e in plan['epics']), 'Wrong parent work package')
    return ids

def branch_issue(pr):
    match = re.fullmatch(r'(?:feature|fix|docs|test|chore)/(\d+)-[a-z0-9][a-z0-9-]*', pr['head']['ref'])
    return int(match[1]) if match else None

def linked_task(pr, plan):
    number = branch_issue(pr)
    task = next((entry for entry in plan['tasks'] if entry['issue_number'] == number), None)
    require(task, 'Issue is not registered in trusted base task-plan')
    # Historical PR metadata remains usable. Ordinary GitHub PRs need no special lines.
    numbers = re.findall(r'^Task: #([0-9]+)[ \t]*$', pr.get('body') or '', re.M)
    plans = re.findall(r'^Plan: ([A-Z0-9-]+)[ \t]*$', pr.get('body') or '', re.M)
    require(not numbers or numbers == [str(number)], 'Task line and branch disagree')
    require(not plans or plans == [task['plan_id']], 'Plan line disagrees with trusted registry')
    return task

def changed_paths(files):
    for item in files:
        yield item['filename']
        if item.get('previous_filename'):
            yield item['previous_filename']

def governance_path(path):
    return path.startswith(('scripts/governance/', 'tests/governance/', 'docs/governance/',
                            '.agents/skills/', '.github/issue_template/')) or path in {
        '.github/codeowners', '.github/task-plan.json', '.github/acceptance.json',
        '.github/pull_request_template.md', '.github/branch-protection.proposed.json',
        '.github/workflows/governance-ci.yml', '.github/workflows/dependency-gate.yml',
        '.github/workflows/issue-graph-sync.yml', '.github/workflows/live-plan-audit.yml',
        'agents.md', 'contributing.md', 'docs/team_workflow.md', 'docs/dependency_management.md',
        'docs/history/genesis_events.jsonl',
    }

def check_paths(task, files, pr=None):
    require(files, 'Changed files unavailable')
    if pr is not None:
        require(type(pr.get('changed_files')) is int and len(files) == pr['changed_files']
                and len({i['filename'] for i in files}) == len(files),
                'Incomplete changed-file list; refusing partial scope validation')
    for path in changed_paths(files):
        require(not governance_path(path.casefold()) or task['plan_id'] == 'F01-GOV',
                'Governance policy changes require the governance task: ' + path)
        continuity = {'report.md', 'docs/README.md', 'docs/PROJECT_STATUS.md',
                      'docs/DEVELOPMENT_ROADMAP.md', 'README.md',
                      f"docs/{task['plan_id']}.md"}
        require(path in continuity or any(
            path.startswith(p) if p.endswith('/') else path == p
            for p in task['allowed_paths']), 'Out-of-task path: ' + path)

def required_checks(task, files):
    """Do not let a frontend-labelled task hide backend changes, or vice versa."""
    names = set(task['required_checks'])
    paths = list(changed_paths(files))
    if any(p.startswith('frontend/') for p in paths):
        names.add('frontend-checks')
    if any(p.startswith('backend/') and not p.startswith('backend/core/schemas/') for p in paths):
        names.add('backend-checks')
    if any(p.startswith('backend/core/schemas/') or p.startswith('tests/contracts/') for p in paths):
        names.add('contract-checks')
    return names

def successful_checks(task, pr, files, api, ci_sha=None, *, extra_checks=()):
    sha = ci_sha or pr['head']['sha']
    allowed = {pr['head']['sha']}
    if pr.get('merged_at') and pr.get('merge_commit_sha'):
        allowed.add(pr['merge_commit_sha'])
    require(sha in allowed, 'CI revision is unrelated to the accepted PR')
    checks = api.pages(f'/commits/{sha}/check-runs?filter=latest', key='check_runs')
    for name in sorted(required_checks(task, files) | set(extra_checks)):
        selected = [c for c in checks if c['name'] == name and c.get('app', {}).get('slug') == 'github-actions']
        require(selected and all(c['status'] == 'completed' and c['conclusion'] == 'success'
                                 for c in selected), 'Missing/failed GitHub Actions check: ' + name)

def verify_acceptance(task, record, api, plan):
    validate_record(task, record)
    issue = api.call(f"/issues/{task['issue_number']}")
    require(issue['state'] == 'closed' and issue.get('state_reason') == 'completed', 'Prerequisite not completed')
    pr = api.call(f"/pulls/{record['pr']}")
    require(pr.get('merged_at') and pr['base']['ref'] == 'main', 'Prerequisite PR is not merged to main')
    require(pr['base']['repo']['full_name'] == plan['repository'], 'Wrong repository')
    require(record.get('head_sha') == pr['head']['sha'], 'Accepted revision differs from PR head')
    require(linked_task(pr, plan)['plan_id'] == task['plan_id'], 'Accepted PR belongs to another task')
    files = api.pages(f"/pulls/{record['pr']}/files")
    check_paths(task, files, pr)
    successful_checks(task, pr, files, api, record.get('ci_sha'))
    return pr

def check_dependencies(task, ids, accepted, api, plan):
    native = api.pages(f"/issues/{task['issue_number']}/dependencies/blocked_by")
    expected = set(task['dependency_issues'])
    require({x['number'] for x in native} == expected,
            'Native dependencies disagree with trusted task-plan')
    for dependency in task['dependencies']:
        dep = ids[dependency]
        number = dep['issue_number']
        require(dep['actual_status'] == 'VERIFIED_COMPLETE',
                f'Prerequisite #{number} is not VERIFIED_COMPLETE')
        require(str(number) in accepted, f'#{number} missing trusted acceptance record')
        verify_acceptance(dep, accepted[str(number)], api, plan)
    return len(expected)

def evaluate(pr, plan, accepted, api, *, merged_ci=False):
    ids = validate_plan(plan, accepted)
    require(pr['base']['repo']['full_name'] == plan['repository'] and pr['base']['ref'] == 'main',
            'Wrong integration target')
    number = branch_issue(pr)
    task = next((entry for entry in ids.values() if entry['issue_number'] == number), None)
    if task is None or task['plan_id'] == 'F01-GOV':
        require(not merged_ci, 'Recovery requires a registered product task')
        return 'No registered product task to audit'
    linked_task(pr, plan)
    issue = api.call(f"/issues/{number}")
    require('pull_request' not in issue and issue.get('state') == 'open',
            'Registered product issue must be open')
    files = api.pages(f"/pulls/{pr['number']}/files")
    check_paths(task, files, pr)
    count = check_dependencies(task, ids, accepted, api, plan)
    if not pr.get('draft'):
        delivered = {item['filename'] for item in files if item.get('status') != 'removed'}
        for path in ('report.md', f"docs/{task['plan_id']}.md"):
            require(path in delivered, 'Missing task delivery report in PR: ' + path)
    if merged_ci:
        # Record both sides of the actual merge. The dependency audit itself is this run.
        for sha in (pr['head']['sha'], pr['merge_commit_sha']):
            successful_checks(task, pr, files, api, sha, extra_checks=('pilot-checks',))
    return f"{task['plan_id']}: all {count} mandatory prerequisites completed"

def same_revision(pr, expected_head=None, policy_sha=None):
    if expected_head:
        require(pr['head']['sha'] == expected_head, 'PR head moved; use the new event run')
    if policy_sha:
        require(pr['base']['sha'] == policy_sha, 'Trusted main moved; rerun against current main')

def verify_merged_revision(pr, head, merge, policy_sha, api):
    """Authenticate the original task PR and its merge on the trusted main history."""
    require(all(isinstance(sha, str) and re.fullmatch(r'[0-9a-f]{40}', sha)
                for sha in (head, merge, policy_sha)), 'Recovery requires full head and merge SHAs')
    require(pr['state'] == 'closed' and pr.get('merged_at')
            and pr.get('merge_commit_sha') == merge, 'PR is not merged at the requested SHA')
    same_revision(pr, head)
    base = pr['base']['sha']
    require(re.fullmatch(r'[0-9a-f]{40}', base) and pr['base']['ref'] == 'main'
            and pr['base']['repo']['full_name'] == api.repo, 'Wrong historical base')
    commit = api.call(f'/git/commits/{merge}')
    parents = [parent['sha'] for parent in commit['parents']]
    if parents == [base]:
        # A squash omits the second parent. Require a signed commit and exact
        # tested tree on a branch that already contained the historical base.
        signature = commit.get('verification') or {}
        require(signature.get('verified') is True and signature.get('reason') == 'valid',
                'Unverified squash signature')
        tree = commit['tree']['sha']
        require(re.fullmatch(r'[0-9a-f]{40}', tree)
                and tree == api.call(f'/git/commits/{head}')['tree']['sha'],
                'Squash differs from tested tree')
        ancestry = api.call(f'/compare/{base}...{head}')
        require(ancestry['status'] == 'ahead' and ancestry['merge_base_commit']['sha'] == base,
                'Squash head does not descend from original base')
    else:
        require(parents == [base, head], 'Merge parents differ from original base and head')
    comparison = api.call(f'/compare/{merge}...{policy_sha}')
    require(comparison['status'] in ('identical', 'ahead')
            and comparison['merge_base_commit']['sha'] == merge,
            'Task merge is outside current main history')
    return base


def historical_json(api, path, base):
    file = api.call(f'/contents/{path}?ref={base}')
    require(file.get('encoding') == 'base64', 'Historical registry content unavailable')
    return json.loads(base64.b64decode(''.join(file['content'].split()), validate=True))


def main():
    parser = argparse.ArgumentParser(description='Read-only pull request dependency and scope audit')
    parser.add_argument('--pr', required=True, type=int)
    parser.add_argument('--expected-head')
    parser.add_argument('--merged-sha', help='Audit an already merged task at this exact SHA')
    parser.add_argument('--policy-sha', required=True)
    args = parser.parse_args()
    try:
        api = GitHub(current_repository(), follow_redirects=False)
        def current_main():
            return api.call('/git/ref/heads/main')['object']['sha']
        require(current_main() == args.policy_sha, 'Trusted main moved; rerun against current main')
        pr = api.call(f'/pulls/{args.pr}')
        if args.merged_sha:
            base = verify_merged_revision(
                pr, args.expected_head, args.merged_sha, args.policy_sha, api)
            plan = historical_json(api, '.github/task-plan.json', base)
            accepted = historical_json(api, '.github/acceptance.json', base)['accepted']
        else:
            same_revision(pr, args.expected_head, args.policy_sha)
            plan = json.loads(Path('.github/task-plan.json').read_text(encoding='utf-8'))
            accepted = json.loads(Path('.github/acceptance.json').read_text(encoding='utf-8'))['accepted']
        plan = effective_plan(plan, api, api.repo)
        result = evaluate(pr, plan, accepted, api, merged_ci=bool(args.merged_sha))
        final = api.call(f'/pulls/{args.pr}')
        same_revision(final, pr['head']['sha'], pr['base']['sha'])
        if args.merged_sha:
            require(final.get('merge_commit_sha') == args.merged_sha, 'Task merge changed')
        require(current_main() == args.policy_sha, 'Trusted main moved during audit')
        print(result)
        if args.merged_sha:
            print(f'PR #{args.pr}, base {base}, head {args.expected_head}, '
                  f'merge {args.merged_sha}, trusted main {args.policy_sha}')
    except (Rejected, RuntimeError, KeyError, TypeError, ValueError, OSError) as exc:
        raise SystemExit('TASK DEPENDENCY AUDIT: ' + str(exc)) from None

if __name__ == '__main__':
    main()
