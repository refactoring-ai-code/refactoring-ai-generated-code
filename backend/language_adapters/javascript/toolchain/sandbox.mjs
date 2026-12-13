// Only the approved sandbox image invokes this launcher with an admitted test plan.
import { createHash } from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
import { startVitest } from "vitest/node";
import ts from "typescript";

const require = createRequire(import.meta.url);
const vitestVersion = require("vitest/package.json").version;
const coverageVersion = require("@vitest/coverage-v8/package.json").version;
const digest = (value) => createHash("sha256").update(value).digest("hex");
const { root, tests, sources, output, language } = JSON.parse(process.argv[2]);
const outputRoot = path.resolve(output);
const allPaths = [...tests, ...sources].map((name) => path.resolve(root, name));
const allowedSources = new Set(sources.map((name) => path.resolve(root, name)));

function buildTypeScript() {
  if (language !== "TYPESCRIPT") return null;
  const options = {
    target: ts.ScriptTarget.ES2022,
    module: ts.ModuleKind.ESNext,
    moduleResolution: ts.ModuleResolutionKind.Bundler,
    jsx: ts.JsxEmit.ReactJSX,
    types: [],
    noEmit: true,
    strict: true,
    skipLibCheck: true,
  };
  const host = ts.createCompilerHost(options);
  const library = path.dirname(require.resolve("typescript/package.json"));
  const trustedLib = path.resolve(library, "lib");
  const fileExists = host.fileExists.bind(host);
  const readFile = host.readFile.bind(host);
  const getSourceFile = host.getSourceFile.bind(host);
  const isAllowed = (name) => {
    const checked = path.resolve(name);
    return allowedSources.has(checked) ||
      (path.dirname(checked) === trustedLib && /^lib[.\w-]*\.d\.ts$/.test(path.basename(checked)));
  };
  host.fileExists = (name) => isAllowed(name) && fileExists(name);
  host.readFile = (name) => isAllowed(name) ? readFile(name) : undefined;
  host.getSourceFile = (name, ...args) => isAllowed(name) ? getSourceFile(name, ...args) : undefined;
  host.getCurrentDirectory = () => root;
  const program = ts.createProgram([...allowedSources], options, host);
  const errors = ts.getPreEmitDiagnostics(program).filter((row) => row.category === ts.DiagnosticCategory.Error);
  return {
    version: ts.version,
    status: errors.length ? "FAILED" : "PASSED",
    codes: [...new Set(errors.map((row) => row.code))].sort((a, b) => a - b),
  };
}

if (allPaths.some((file) => !file.startsWith(path.resolve(root) + path.sep))) {
  throw new Error("Test plan escapes the selected component");
}
fs.mkdirSync(outputRoot, { mode: 0o700 });
const rawCoverage = path.join(outputRoot, "v8");
const build = buildTypeScript();
const statusMap = { passed: "PASSED", failed: "FAILED", skipped: "SKIPPED" };
const caseRows = [];
let runFinished = false;
const reporter = {
  onTestRunEnd(modules, unhandledErrors) {
    runFinished = modules.length === tests.length && unhandledErrors.length === 0;
    for (const mod of modules) {
      const file = mod.relativeModuleId.split(path.sep).join("/");
      if (!tests.includes(file)) runFinished = false;
      for (const test of mod.children.allTests()) {
        caseRows.push([
          "case:" + digest(file + "\0" + test.fullName),
          statusMap[test.result().state] || "UNVERIFIED",
        ]);
      }
    }
  },
};

const instance = await startVitest([], {
  root,
  config: false,
  watch: false,
  include: tests,
  globals: true,
  passWithNoTests: false,
  maxWorkers: 1,
  fileParallelism: false,
  pool: "forks",
  retry: 0,
  allowOnly: false,
  testTimeout: 5000,
  reporters: [reporter],
  coverage: sources.length ? {
    enabled: true, provider: "v8", include: sources,
    reporter: ["json"], reportsDirectory: rawCoverage, reportOnFailure: true,
  } : { enabled: false },
}, {
  configFile: false,
  envFile: false,
  cacheDir: path.join(outputRoot, "cache"),
  server: { fs: { strict: true, allow: [root, path.dirname(new URL(import.meta.url).pathname)] } },
});
await instance.close();

function readCoverage() {
  const file = path.join(rawCoverage, "coverage-final.json");
  if (!fs.existsSync(file) || fs.statSync(file).size > 512 * 1024) return null;
  const measured = JSON.parse(fs.readFileSync(file, "utf8"));
  const byFile = {};
  for (const [fileName, row] of Object.entries(measured)) {
    const original = path.resolve(fileName);
    if (!allowedSources.has(original)) return null;
    const id = path.relative(root, original).split(path.sep).join("/");
    if (Object.hasOwn(byFile, id)) return null;
    const lines = new Map();
    for (const [key, item] of Object.entries(row.statementMap)) {
      const hit = row.s[key];
      const line = item.start.line;
      if (!Number.isInteger(line) || line <= 0 || !Number.isInteger(hit) || hit < 0) return null;
      lines.set(line, Math.max(lines.get(line) || 0, hit));
    }
    byFile[id] = [...lines].sort((a, b) => a[0] - b[0]);
  }
  return { version: coverageVersion, files: byFile };
}

const exitCode = process.exitCode ? 1 : 0;
let coverage = null;
try {
  coverage = readCoverage();
} catch {
  // A missing or malformed coverage report does not erase completed test observations.
}
const normalized = {
  node: process.versions.node,
  build,
  test: { version: vitestVersion, complete: runFinished, exit_code: exitCode, cases: caseRows },
  coverage,
};
fs.writeFileSync(path.join(outputRoot, "jsts.json"), JSON.stringify(normalized), { flag: "wx" });
process.exitCode = exitCode;
