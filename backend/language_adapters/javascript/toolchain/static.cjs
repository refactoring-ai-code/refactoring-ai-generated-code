"use strict";

// Only the repository's parser and fixed linter see these in-memory source strings.
const fs = require("node:fs");
const { createHash } = require("node:crypto");
const path = require("node:path").posix;
const ts = require("typescript");
const { Linter } = require("eslint");
const tsParser = require("@typescript-eslint/parser");
const parserVersion = require("@typescript-eslint/parser/package.json").version;

const rules = {
  "no-constant-condition": "error",
  "no-debugger": "error",
  "no-empty": "error",
};
const configFiles = ["**/*.{js,mjs,cjs,jsx,ts,mts,cts,tsx}"];
const sources = JSON.parse(fs.readFileSync(0, "utf8"));
const files = new Map(sources.map(({ name, text }) => [
  name, ts.createSourceFile(name, text, ts.ScriptTarget.Latest, true, ts.getScriptKindFromFileName(name.toLowerCase())),
]));
const linter = new Linter({ configType: "flat" });

function range(file, start, end) {
  if (start == null || end == null || start < 0 || end <= start || end > file.text.length) {
    return null;
  }
  const point = (offset) => {
    const { line, character } = file.getLineAndCharacterOfPosition(offset);
    return [line + 1, [...file.text.slice(offset - character, offset)].length + 1];
  };
  return [...point(start), ...point(end)];
}

function moduleTarget(filename, name) {
  if (!name.startsWith("./") && !name.startsWith("../")) {
    return { reason: "EXTERNAL_OR_UNRESOLVED_MODULE" };
  }
  const normalized = path.normalize(path.join(path.dirname(filename), name));
  if (normalized.startsWith("../") || path.isAbsolute(normalized)) {
    return { reason: "MODULE_OUTSIDE_COMPONENT" };
  }
  const explicit = path.extname(normalized);
  const endings = /\.(tsx?|mts|cts)$/.test(filename)
    ? [".ts", ".tsx", ".mts", ".cts"] : [".js", ".jsx", ".mjs", ".cjs"];
  const mapped = { ".js": ".ts", ".jsx": ".tsx", ".mjs": ".mts", ".cjs": ".cts" }[explicit];
  const possibilities = explicit
    ? [normalized, ...(mapped && endings.includes(mapped)
        ? [normalized.slice(0, -explicit.length) + mapped] : [])]
    : endings.flatMap((ending) => [normalized + ending, path.join(normalized, "index" + ending)]);
  const candidates = possibilities.filter((candidate) => files.has(candidate));
  return candidates.length === 1 ? { target: candidates[0] } : {
    reason: candidates.length ? "AMBIGUOUS_MODULE" : "MODULE_NOT_IN_COMPONENT",
  };
}

function observations(file) {
  const symbols = [];
  const imports = [];
  const addImport = (node, result) => {
    imports.push({ ...result, span: range(file, node.getStart(file), node.getEnd()) });
  };
  function walk(node) {
    if ((ts.isFunctionDeclaration(node) || ts.isMethodDeclaration(node) ||
         ts.isConstructorDeclaration(node)) && node.body &&
         (ts.isConstructorDeclaration(node) || (node.name && ts.isIdentifier(node.name)))) {
      const name = node.name?.text ?? "constructor";
      const header = file.text.slice(node.getStart(file), node.body.getStart(file));
      const mods = ts.getCombinedModifierFlags(node);
      symbols.push({
        name,
        span: range(file, node.getStart(file), node.getEnd()),
        signature: name + "#" + createHash("sha256").update(header).digest("hex"),
        publicApi: (mods & ts.ModifierFlags.Private) ? false :
          (mods & (ts.ModifierFlags.Export | ts.ModifierFlags.Public)) ? true : null,
      });
    } else if (
      (ts.isFunctionDeclaration(node) || ts.isClassDeclaration(node) ||
        ts.isInterfaceDeclaration(node) || ts.isTypeAliasDeclaration(node) ||
        ts.isEnumDeclaration(node) || ts.isVariableDeclaration(node)) &&
      node.name && ts.isIdentifier(node.name)
    ) {
      symbols.push({
        name: node.name.text,
        span: range(file, node.name.getStart(file), node.name.getEnd()),
      });
    }
    if ((ts.isImportDeclaration(node) || ts.isExportDeclaration(node)) &&
        node.moduleSpecifier && ts.isStringLiteral(node.moduleSpecifier)) {
      addImport(node.moduleSpecifier, moduleTarget(file.fileName, node.moduleSpecifier.text));
    }
    if (ts.isCallExpression(node) && node.expression.kind === ts.SyntaxKind.ImportKeyword) {
      addImport(node.expression, { reason: "DYNAMIC_IMPORT" });
    }
    if (ts.isCallExpression(node) && ts.isIdentifier(node.expression) &&
        node.expression.text === "require") {
      addImport(node.expression, { reason: "COMMONJS_BINDING_UNVERIFIED" });
    }
    if (symbols.length + imports.length > 4096) throw new Error("observation limit");
    ts.forEachChild(node, walk);
  }
  walk(file);
  return { symbols, imports };
}

function scan(file) {
  const filename = file.fileName.replace(/\.[^.]+$/, (suffix) => suffix.toLowerCase());
  const useTypeScript = /\.(tsx?|mts|cts)$/.test(filename);
  const lint = linter.verify(file.text, [{
    files: configFiles,
    linterOptions: { reportUnusedDisableDirectives: "off" },
    languageOptions: {
      ...(useTypeScript ? { parser: tsParser } : {}),
      sourceType: /\.(cjs|cts)$/.test(filename) ? "commonjs" : "module",
      parserOptions: {
        ecmaVersion: "latest",
        ecmaFeatures: { jsx: /\.jsx$/.test(filename) },
      },
    },
    rules,
  }], { filename, allowInlineConfig: false });
  const diagnostics = file.parseDiagnostics.map((item) => ({
    code: item.code,
    span: range(file, item.start, item.start == null ? null : item.start + (item.length || 1)),
  }));
  // The TypeScript grammar also accepts type syntax in .js. Espree validates real JS.
  const syntaxError = diagnostics.length > 0 || (!useTypeScript && lint.some((item) => item.fatal));
  const measured = !syntaxError && !lint.some((item) => !Object.hasOwn(rules, item.ruleId));
  const position = (line, column) => line && column
    ? file.getPositionOfLineAndCharacter(line - 1, column - 1) : null;
  const findings = measured ? lint.map((item) => ({
    rule: item.ruleId,
    span: range(file, position(item.line, item.column), position(item.endLine, item.endColumn)),
  })) : [];
  return {
    path: file.fileName, status: syntaxError ? "SYNTAX_ERROR" : "PARSED", diagnostics,
    quality: measured ? "MEASURED" : "UNAVAILABLE", findings,
    // A module anchor must not shadow a callable that is the first statement.
    module_span: file.statements.length
      ? range(file, file.statements[0].getStart(file),
              file.statements[0].getFirstToken(file)?.getEnd()) : null,
    ...(syntaxError ? { symbols: [], imports: [] } : observations(file)),
  };
}

const result = {
  node: process.versions.node,
  typescript: ts.version,
  eslint: Linter.version,
  typescript_parser: parserVersion,
  rules,
  reports: [...files.values()].map(scan),
};
const encoded = JSON.stringify(result);
if (Buffer.byteLength(encoded) > 4 * 1024 * 1024) process.exit(2);
process.stdout.write(encoded);
