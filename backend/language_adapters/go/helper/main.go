// Read verified Go source from stdin. Never execute source from the analyzed project.
package main

import (
	"encoding/json"
	"fmt"
	"go/ast"
	"go/build"
	"go/importer"
	"go/parser"
	"go/token"
	"go/types"
	"io"
	"os"
	"path"
	"runtime"
	"sort"
	"strconv"
	"strings"
)

type request struct {
	Module, Language string
	Files            map[string]string
}

type position [2]int

type declaration struct {
	Key, Name, Signature string
	Range                position
	Public               bool
}

type edge struct {
	Owner, Target, Relationship, Reason string
	Range                               position
}

type diagnostic struct {
	Rule  string
	Range position
}

type fileReport struct {
	Path, Reason string
	Declarations []declaration
	Edges        []edge
	Diagnostics  []diagnostic
}

type source struct {
	syntax *ast.File
	report *fileReport
}

type group struct {
	path       string
	files      []*source
	info       *types.Info
	pkg        *types.Package
	checking   bool
	typeErrors bool
}

type analyzer struct {
	set     *token.FileSet
	groups  map[string]*group
	std     types.Importer
	lang    string
	symbols map[types.Object]string
}

func (a *analyzer) Import(name string) (*types.Package, error) {
	if g := a.groups[name]; g != nil {
		return a.check(g)
	}
	pkg, err := build.Default.Import(name, "", build.FindOnly)
	if err == nil && pkg.Goroot {
		return a.std.Import(name)
	}
	return nil, fmt.Errorf("import outside admitted module or standard library")
}

func (a *analyzer) check(g *group) (*types.Package, error) {
	if g.checking {
		return nil, fmt.Errorf("local import cycle")
	}
	if g.pkg != nil {
		return g.pkg, nil
	}
	g.checking = true
	defer func() { g.checking = false }()
	g.info = &types.Info{
		Types:      make(map[ast.Expr]types.TypeAndValue),
		Defs:       make(map[*ast.Ident]types.Object),
		Uses:       make(map[*ast.Ident]types.Object),
		Instances:  make(map[*ast.Ident]types.Instance),
		Selections: make(map[*ast.SelectorExpr]*types.Selection),
	}
	files := make([]*ast.File, 0, len(g.files))
	for _, file := range g.files {
		files = append(files, file.syntax)
	}
	config := types.Config{
		Importer: a, GoVersion: a.lang, Sizes: types.SizesFor("gc", "amd64"),
		Error: func(error) { g.typeErrors = true },
	}
	pkg, err := config.Check(g.path, a.set, files, g.info)
	g.pkg = pkg
	return pkg, err
}

func (a *analyzer) span(node ast.Node) position {
	f := a.set.File(node.Pos())
	return position{f.Offset(node.Pos()), f.Offset(node.End())}
}

func (a *analyzer) declare(g *group, s *source, id *ast.Ident, node ast.Node) string {
	obj := g.info.Defs[id]
	span := a.span(node)
	key := fmt.Sprintf("%s:%d:%s", s.report.Path, span[0], id.Name)
	var signature string
	if obj != nil {
		a.symbols[obj] = key
		signature = types.ObjectString(obj, func(pkg *types.Package) string { return pkg.Path() })
	}
	s.report.Declarations = append(s.report.Declarations, declaration{
		Key: key, Name: id.Name, Signature: signature, Range: span, Public: id.IsExported(),
	})
	return key
}

func (a *analyzer) declarations(g *group, s *source) {
	for _, item := range s.syntax.Decls {
		switch d := item.(type) {
		case *ast.FuncDecl:
			a.declare(g, s, d.Name, d)
		case *ast.GenDecl:
			for _, spec := range d.Specs {
				switch spec := spec.(type) {
				case *ast.TypeSpec:
					a.declare(g, s, spec.Name, spec)
				case *ast.ValueSpec:
					for _, name := range spec.Names {
						if name.Name != "_" {
							a.declare(g, s, name, spec)
						}
					}
				}
			}
		}
	}
}

func callable(info *types.Info, x ast.Expr) (types.Object, string) {
	switch expr := ast.Unparen(x).(type) {
	case *ast.IndexExpr:
		if id, ok := ast.Unparen(expr.X).(*ast.Ident); ok {
			if _, instantiated := info.Instances[id]; instantiated {
				return callable(info, expr.X)
			}
		}
		if sel, ok := ast.Unparen(expr.X).(*ast.SelectorExpr); ok {
			if _, instantiated := info.Instances[sel.Sel]; instantiated {
				return callable(info, expr.X)
			}
		}
		return nil, "DYNAMIC_CALL"
	case *ast.IndexListExpr:
		return callable(info, expr.X)
	case *ast.Ident:
		return info.Uses[expr], ""
	case *ast.SelectorExpr:
		if selection := info.Selections[expr]; selection != nil {
			if _, dynamic := selection.Recv().Underlying().(*types.Interface); dynamic {
				return nil, "DYNAMIC_DISPATCH"
			}
		}
		return info.Uses[expr.Sel], ""
	default:
		return nil, "DYNAMIC_CALL"
	}
}

func (a *analyzer) references(g *group, s *source, anchors map[string]string) {
	file := s.report
	anchor := file.Path + ":package"
	file.Declarations = append(file.Declarations, declaration{
		Key: anchor, Name: s.syntax.Name.Name, Range: a.span(s.syntax.Name),
	})
	for _, spec := range s.syntax.Imports {
		name, err := strconv.Unquote(spec.Path.Value)
		target := anchors[name]
		reason := ""
		switch {
		case err != nil:
			reason = "IMPORT_UNVERIFIED"
		case target == "":
			reason = "EXTERNAL_OR_UNAVAILABLE_IMPORT"
		}
		file.Edges = append(file.Edges, edge{anchor, target, "IMPORT", reason, a.span(spec)})
	}
	for _, item := range s.syntax.Decls {
		owner := anchor
		if fn, ok := item.(*ast.FuncDecl); ok {
			if key := a.symbols[g.info.Defs[fn.Name]]; key != "" {
				owner = key
			}
		}
		ast.Inspect(item, func(node ast.Node) bool {
			switch node := node.(type) {
			case *ast.CallExpr:
				if g.info.Types[node.Fun].IsType() {
					return true
				}
				object, reason := callable(g.info, node.Fun)
				var target string
				switch obj := object.(type) {
				case *types.Func:
					target = a.symbols[obj.Origin()]
					if target == "" {
						reason = "EXTERNAL_OR_UNAVAILABLE_SYMBOL"
					}
				case *types.Builtin:
					reason = "GO_BUILTIN"
				case *types.Var:
					reason = "DYNAMIC_CALL"
				}
				if target == "" && reason == "" {
					reason = "CALL_TARGET_UNRESOLVED"
				}
				file.Edges = append(file.Edges, edge{owner, target, "CALL", reason, a.span(node)})
			case *ast.BinaryExpr:
				if node.Op == token.EQL || node.Op == token.NEQ {
					if g.info.Uses[ident(node.X)] == types.Universe.Lookup("true") ||
						g.info.Uses[ident(node.X)] == types.Universe.Lookup("false") ||
						g.info.Uses[ident(node.Y)] == types.Universe.Lookup("true") ||
						g.info.Uses[ident(node.Y)] == types.Universe.Lookup("false") {
						file.Diagnostics = append(file.Diagnostics, diagnostic{
							Rule: "go-redundant-bool-comparison", Range: a.span(node),
						})
					}
				}
			}
			return true
		})
	}
}

func ident(x ast.Expr) *ast.Ident {
	id, _ := ast.Unparen(x).(*ast.Ident)
	return id
}

func analyze(input request) []*fileReport {
	set := token.NewFileSet()
	build.Default.GOOS, build.Default.GOARCH, build.Default.CgoEnabled = "linux", "amd64", false
	context := build.Default
	context.OpenFile = func(name string) (io.ReadCloser, error) {
		text, ok := input.Files[name]
		if !ok {
			return nil, os.ErrNotExist
		}
		return io.NopCloser(strings.NewReader(text)), nil
	}
	context.JoinPath = path.Join
	a := analyzer{
		set: set, groups: map[string]*group{}, std: importer.ForCompiler(set, "source", nil),
		lang: input.Language, symbols: map[types.Object]string{},
	}
	paths := make([]string, 0, len(input.Files))
	for name := range input.Files {
		paths = append(paths, name)
	}
	sort.Strings(paths)
	reports := make([]*fileReport, 0, len(paths))
	for _, name := range paths {
		report := &fileReport{Path: name}
		reports = append(reports, report)
		match, err := context.MatchFile(path.Dir(name), path.Base(name))
		if err != nil || !match {
			report.Reason = "GO_BUILD_CONSTRAINT_OR_FILE_NAME"
			continue
		}
		file, err := parser.ParseFile(set, name, input.Files[name], parser.SkipObjectResolution)
		if err != nil {
			report.Reason = "GO_PARSE_ERROR"
			continue
		}
		importPath := input.Module
		if dir := path.Dir(name); dir != "." {
			importPath += "/" + dir
		}
		if strings.HasSuffix(file.Name.Name, "_test") {
			importPath += "_test"
		}
		g := a.groups[importPath]
		if g == nil {
			g = &group{path: importPath}
			a.groups[importPath] = g
		}
		g.files = append(g.files, &source{file, report})
	}
	keys := make([]string, 0, len(a.groups))
	for key := range a.groups {
		keys = append(keys, key)
	}
	sort.Strings(keys)
	anchors := map[string]string{}
	for _, key := range keys {
		g := a.groups[key]
		_, _ = a.check(g)
		if !g.typeErrors {
			anchors[key] = g.files[0].report.Path + ":package"
		}
		for _, file := range g.files {
			a.declarations(g, file)
		}
	}
	for _, key := range keys {
		g := a.groups[key]
		for _, file := range g.files {
			if g.typeErrors {
				file.report.Reason = "GO_TYPES_INCOMPLETE"
			}
			a.references(g, file, anchors)
		}
	}
	return reports
}

func main() {
	var input request
	if err := json.NewDecoder(io.LimitReader(os.Stdin, 4<<20)).Decode(&input); err != nil {
		fmt.Fprintln(os.Stderr, "invalid analyzer input")
		os.Exit(2)
	}
	if err := json.NewEncoder(os.Stdout).Encode(struct {
		Version string
		Files   []*fileReport
	}{runtime.Version(), analyze(input)}); err != nil {
		os.Exit(2)
	}
}
