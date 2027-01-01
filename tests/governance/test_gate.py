import copy,json,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts/governance'))
from gate import evaluate,verify_acceptance,validate_plan,Rejected
LIVE_PLAN=json.loads((Path(__file__).resolve().parents[2]/'.github/task-plan.json').read_text())
# Stable synthetic pre-handoff fixture: tests must not silently change when
# the real team's active rotation advances on main.
PLAN=copy.deepcopy(LIVE_PLAN)
next(t for t in PLAN['tasks'] if t['plan_id']=='F15-HANDIN')['actual_status']='NOT STARTED'
PLAN['sequential_execution'].update(
 active_owner='cakarburkayy',
 active_task_plan_id='F00-PLAN',
 rotation_index=0,
 next_owner_if_accepted='caferkilinc',
 last_confirmed_task_id=None,
 last_confirmed_commit=None,
 last_accepted_handoff_key=None,
 handoff_confirmed=False,
)
class API:
 def __init__(self):
  self.issue={'state':'closed','state_reason':'completed'}
  self.pr={'number':101,'body':'Task: #8\nPlan: F00-PLAN','head':{'ref':'docs/8-scope','sha':'abc'},'base':{'ref':'main','repo':{'full_name':PLAN['repository']}},'merged_at':'2026-10-25T12:00:00Z','user':{'login':'cakarburkayy'}}
  self.pr.update(changed_files=1,state='open',draft=False)
  self.pr['base']['sha']='base'
  self.checks=[{'name':c,'status':'completed','conclusion':'success','app':{'slug':'github-actions'}} for c in PLAN['tasks'][0]['required_checks']]
  self.dependencies=[];self.files=[{'filename':'docs/DECISIONS/scope.md'}]
 def call(self,path,**kw):
  if '/pulls/' in path:return self.pr
  return self.issue
 def pages(self,path,key=None):
  for suffix,rows in [('/files',self.files),('/check-runs',self.checks),('/dependencies/',self.dependencies)]:
   if suffix in path:return rows
  raise RuntimeError('Unexpected request')
class GateTests(unittest.TestCase):
 def setUp(self):
  self.p=copy.deepcopy(PLAN);self.a=API();self.t=self.p['tasks'][0];self.r={'pr':101,'head_sha':'abc','evidence':['https://github.com/caferkilinc/refactoring-ai-generated-code/pull/101']}
 def accept(self):verify_acceptance(self.t,self.r,self.a,self.p)
 def test_accepted_evidence_passes(self):self.accept()
 def test_closed_alone_fails(self):
  with self.assertRaises(Rejected):verify_acceptance(self.t,None,self.a,self.p)
 def test_unmerged_fails(self):
  self.a.pr['merged_at']=None
  with self.assertRaises(Rejected):self.accept()
 def test_stale_sha_fails(self):
  self.r['head_sha']='old'
  with self.assertRaises(Rejected):self.accept()
 def test_failed_ci_fails(self):
  self.a.checks[0]['conclusion']='failure'
  with self.assertRaises(Rejected):self.accept()
 def test_untrusted_check_fails(self):
  self.a.checks[0]['app']['slug']='other'
  with self.assertRaises(Rejected):self.accept()
 def test_missing_check_fails(self):
  self.a.checks=[]
  with self.assertRaises(Rejected):self.accept()
 def test_missing_evidence_fails(self):
  self.r['evidence']=[]
  with self.assertRaises(Rejected):self.accept()
 def test_independent_branch_allowed(self):
  self.a.issue={'state':'open'}
  self.a.files += [{'filename':'report.md'},{'filename':'docs/F00-PLAN.md'}]
  self.a.pr['changed_files']=len(self.a.files)
  self.assertIn('all 0',evaluate(self.a.pr,self.p,{},self.a))
 def test_mandatory_dependency_blocks(self):
  self.p['sequential_execution']['active_task_plan_id']='F00-V0'
  self.a.issue={'state':'open'};self.a.pr.update(body='Task: #9\nPlan: F00-V0',head={'ref':'feature/9-pilot','sha':'def'});self.a.files=[{'filename':'experiments/pilot/Main.java'}];self.a.dependencies=[{'number':8}]
  with self.assertRaises(Rejected):evaluate(self.a.pr,self.p,{},self.a)
 def test_completed_dependency_reopens_gate(self):
  self.p['sequential_execution']['active_task_plan_id']='F00-V0'
  pr=copy.deepcopy(self.a.pr);pr.update(body='Task: #9\nPlan: F00-V0',head={'ref':'feature/9-pilot','sha':'def'},number=102)
  original=self.a
  pr['changed_files']=3
  class Complete(API):
   def call(self,path,**kw):return {'state':'open'} if path=='/issues/9' else original.call(path,**kw)
   def pages(self,path,key=None):
    if path=='/pulls/102/files':return [{'filename':'experiments/pilot/Main.java'},{'filename':'report.md'},{'filename':'docs/F00-V0.md'}]
    if '/dependencies/' in path:return [{'number':8}]
    return original.pages(path,key)
  self.assertIn('all 1',evaluate(pr,self.p,{'8':self.r},Complete()))
 def test_native_completed_dependency_without_acceptance_rejected(self):
  pr=copy.deepcopy(self.a.pr)
  pr.update(body='Closes #11',head={'ref':'feature/11-contract','sha':'def'},number=102)
  self.a.files=[{'filename':'.github/workflows/contract-checks.yml'}]
  self.a.dependencies=[{'number':8}]
  completed={'state':'closed','state_reason':'completed'}
  self.a.call=lambda path: {'state':'open'} if path=='/issues/11' else completed
  with self.assertRaisesRegex(Rejected,'missing trusted acceptance record'):
   evaluate(pr,self.p,{},self.a)
 def test_governance_maintenance_does_not_consume_product_turn(self):
  self.a.pr.update(body=None,head={'ref':'chore/1-governance-cleanup'})
  before=copy.deepcopy(self.p)
  self.assertIn('No registered product task',evaluate(self.a.pr,self.p,{},self.a))
  self.assertEqual(before,self.p)
 def test_native_mismatch_fails(self):
  self.a.issue={'state':'open'};self.a.dependencies=[{'number':19}]
  with self.assertRaises(Rejected):evaluate(self.a.pr,self.p,{},self.a)
 def test_api_failure_cannot_pass(self):
  self.a.call=lambda *a,**kw:(_ for _ in ()).throw(RuntimeError('API unavailable'))
  with self.assertRaises(RuntimeError):self.accept()
 def test_branch_body_disagreement_fails(self):
  self.a.pr['body']='Task: #9\nPlan: F00-PLAN'
  with self.assertRaises(Rejected):evaluate(self.a.pr,self.p,{},self.a)
 def test_unknown_issue_fails(self):
  self.a.pr.update(body='Task: #999\nPlan: F00-PLAN',head={'ref':'docs/999-other'})
  self.assertIn('No registered product task', evaluate(self.a.pr,self.p,{},self.a))
 def test_research_scope_cannot_hide_app_code(self):
  self.a.issue={'state':'open'};self.a.files=[{'filename':'backend/app.py'}]
  with self.assertRaises(Rejected):evaluate(self.a.pr,self.p,{},self.a)
 def test_cycle_fails(self):
  self.p['tasks'][0]['dependencies']=['F00-V0']
  with self.assertRaises(Rejected):validate_plan(self.p)
 def test_p1_cannot_block_p0(self):
  other=next(t for t in self.p['tasks'] if t['plan_id']=='F07B-PILOT')
  other['priority']='P1'
  self.p['tasks'][0]['dependencies']=['F07B-PILOT']
  with self.assertRaises(Rejected):validate_plan(self.p)
 def test_unknown_prerequisite_fails_closed(self):
  self.p['tasks'][0]['dependencies']=['UNKNOWN']
  with self.assertRaises(Rejected):validate_plan(self.p)
 def test_owner_approved_first_delivery_is_all_p0(self):
  self.assertTrue(all(t['priority']=='P0' for t in self.p['tasks']))
 def test_rotation_mismatch_fails_closed(self):
  self.p['sequential_execution']['active_owner']='caferkilinc'
  with self.assertRaisesRegex(Rejected,'rotation index'):validate_plan(self.p)
 def test_report_scope_is_allowed_without_bypassing_governance_policy(self):
  from gate import check_paths
  self.assertIsNone(check_paths(self.t,[{'filename':p} for p in ['report.md','README.md','docs/README.md','docs/F00-PLAN.md']]))
  with self.assertRaisesRegex(Rejected,'Out-of-task path'):
   check_paths(self.t,[{'filename':'docs/unrelated.md'}])
 def test_non_draft_requires_task_reports(self):
  self.a.issue={'state':'open'}
  with self.assertRaisesRegex(Rejected,'Missing task delivery report'):
   evaluate(self.a.pr,self.p,{},self.a)
  self.a.files += [{'filename':'report.md'},{'filename':'docs/F00-PLAN.md','status':'removed'}]
  self.a.pr['changed_files']=len(self.a.files)
  with self.assertRaisesRegex(Rejected,'docs/F00-PLAN.md'):
   evaluate(self.a.pr,self.p,{},self.a)
 def test_draft_can_be_incomplete(self):
  self.a.issue={'state':'open'};self.a.pr['draft']=True
  self.assertIn('all 0',evaluate(self.a.pr,self.p,{},self.a))
class RegistryTests(unittest.TestCase):
    def test_checked_in_plan_matches_its_ledger(self):
        path = Path(__file__).resolve().parents[2] / '.github/acceptance.json'
        accepted = json.loads(path.read_text(encoding='utf-8'))['accepted']
        validate_plan(LIVE_PLAN, accepted)
        self.assertEqual(set(accepted), {str(t['issue_number']) for t in LIVE_PLAN['tasks']
                                        if t['actual_status'] == 'VERIFIED_COMPLETE'})


class CompletionTests(unittest.TestCase):
    def setUp(self):
        self.plan = copy.deepcopy(PLAN)
        for task in self.plan['tasks']:
            task['actual_status'] = 'VERIFIED_COMPLETE'
        self.records = {
            str(t['issue_number']): dict(pr=i, head_sha=f'{i:040x}', ci_sha=f'{i+100:040x}',
                                         evidence=[f'https://example.org/pull/{i}'])
            for i, t in enumerate(self.plan['tasks'], 1)
        }
        last = self.records['37']
        self.state = self.plan['sequential_execution']
        self.state.update(active_task_plan_id=None, active_owner=None, next_owner_if_accepted=None,
                          last_confirmed_task_id='F15-HANDIN', last_confirmed_commit=last['ci_sha'],
                          last_accepted_handoff_key='F15-HANDIN:' + last['head_sha'])

    def test_complete_plan_allows_maintenance_without_an_assignment(self):
        api = API()
        api.pr['head']['ref'] = 'chore/1-maintenance'
        before = copy.deepcopy(self.plan)
        self.assertIn('No registered product task', evaluate(api.pr, self.plan, self.records, api))
        self.assertEqual(self.plan, before)

    def test_incomplete_plan_still_requires_rotation(self):
        for status in ('BLOCKED', 'ASSIGNED', 'NOT STARTED'):
            with self.subTest(status=status), self.assertRaises(Rejected):
                self.plan['tasks'][0]['actual_status'] = status
                validate_plan(self.plan, self.records)

    def test_no_stale_assignment_or_missing_null_fields(self):
        for field, value in [('active_task_plan_id', 'F15-HANDIN'), ('active_owner', 'cakarburkayy'),
                             ('next_owner_if_accepted', 'caferkilinc')]:
            for missing in (True, False):
                with self.subTest(field=field, missing=missing), self.assertRaises(Rejected):
                    if missing:
                        del self.state[field]
                    else:
                        self.state[field] = value
                    validate_plan(self.plan, self.records)
                self.state[field] = None

    def test_ledger_must_cover_exactly_the_registered_tasks(self):
        for number in ('1', '37', '999'):
            ledger = self.records.copy()
            if number in ledger:
                del ledger[number]
            else:
                ledger[number] = ledger['1']
            with self.subTest(number=number), self.assertRaisesRegex(Rejected, 'one acceptance'):
                validate_plan(self.plan, ledger)

    def test_reusing_another_task_record_is_rejected(self):
        self.records['1'] = self.records['8']
        with self.assertRaisesRegex(Rejected, 'distinct task PRs'):
            validate_plan(self.plan, self.records)

    def test_invalid_older_record_prevents_completion(self):
        for field, value in [('pr', False), ('head_sha', 'bad'), ('ci_sha', None),
                             ('evidence', []), ('evidence', ['http://example.org'])]:
            ledger = {**self.records, '1': {**self.records['1'], field: value}}
            with self.subTest(field=field, value=value), self.assertRaises(Rejected):
                validate_plan(self.plan, ledger)

    def test_final_confirmation_is_bound_to_record(self):
        for field, value in [('last_confirmed_task_id', 'F15-EXPERIMENT'),
                             ('last_confirmed_commit', 'e' * 40),
                             ('last_accepted_handoff_key', 'F15-HANDIN:' + 'f' * 40)]:
            plan = copy.deepcopy(self.plan)
            plan['sequential_execution'][field] = value
            with self.subTest(field=field), self.assertRaises(Rejected):
                validate_plan(plan, self.records)

if __name__=='__main__':unittest.main()
