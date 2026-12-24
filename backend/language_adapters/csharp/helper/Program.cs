using System.Text.Json;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;
using Microsoft.CodeAnalysis.Operations;
using Microsoft.CodeAnalysis.Text;

var json = new JsonSerializerOptions(JsonSerializerDefaults.Web);
var inputs = JsonSerializer.Deserialize<InputFile[]>(Console.OpenStandardInput(), json)
    ?? throw new InvalidDataException("Missing source inventory.");
var options = new CSharpParseOptions(LanguageVersion.CSharp14);
var trees = inputs.Select(file => CSharpSyntaxTree.ParseText(file.Text, options, file.Path)).ToArray();
// Use runtime framework metadata only. Never evaluate a submitted project,
// import its dependencies, run generators, or load any submitted assembly.
var framework = Path.GetDirectoryName(typeof(object).Assembly.Location)!;
var references = Directory.EnumerateFiles(framework, "*.dll")
    .Where(path => Path.GetFileName(path).StartsWith("System.", StringComparison.Ordinal)
        || Path.GetFileName(path) is "mscorlib.dll" or "netstandard.dll")
    .OrderBy(path => path, StringComparer.Ordinal)
    .Select(path => MetadataReference.CreateFromFile(path));
var compilation = CSharpCompilation.Create("SourceObservation", trees, references,
    new CSharpCompilationOptions(OutputKind.DynamicallyLinkedLibrary, nullableContextOptions: NullableContextOptions.Enable));
var observations = new Observation(compilation);
var files = trees.Select(observations.Read).ToArray();
var diagnostics = compilation.GetDiagnostics();
var warnings = diagnostics.Where(item => item.Severity == DiagnosticSeverity.Warning && item.Location.IsInSource)
    .Select(item => new Warning(item.Id, item.Location.SourceTree!.FilePath,
        Observation.Position(item.Location.SourceTree!, item.Location.SourceSpan))).ToArray();
JsonSerializer.Serialize(Console.OpenStandardOutput(), new
{
    roslyn = typeof(CSharpCompilation).Assembly.GetName().Version!.ToString(),
    runtime = Environment.Version.ToString(),
    files,
    warnings,
    semanticErrors = diagnostics.Count(item => item.Severity == DiagnosticSeverity.Error),
}, json);

record InputFile(string Path, string Text);
record Declaration(string Key, string Name, string Signature, int[] Range, bool? PublicApi, int[]? Callable);
record Dependency(string? Owner, string? Target, string Relationship, string? Reason, int[] Range);
record FileObservation(string Path, string[] SyntaxErrors, Declaration[] Declarations, Dependency[] Dependencies);
record Warning(string Rule, string Path, int[] Range);

sealed class Observation(CSharpCompilation compilation)
{
    public FileObservation Read(SyntaxTree tree)
    {
        var syntaxErrors = tree.GetDiagnostics().Where(item => item.Severity == DiagnosticSeverity.Error)
            .Select(item => item.Id).Distinct(StringComparer.Ordinal).ToArray();
        if (syntaxErrors.Length != 0)
            return new(tree.FilePath, syntaxErrors, [], []);

        var model = compilation.GetSemanticModel(tree);
        var nodes = tree.GetRoot().DescendantNodes().ToArray();
        var declarations = nodes.Select(node => Declared(model, node)).OfType<Declaration>().ToArray();
        var dependencies = nodes.Select(node => Reference(model, node)).OfType<Dependency>().ToArray();
        return new(tree.FilePath, syntaxErrors, declarations, dependencies);
    }

    static Declaration? Declared(SemanticModel model, SyntaxNode node)
    {
        var token = node switch
        {
            BaseTypeDeclarationSyntax type => type.Identifier,
            DelegateDeclarationSyntax type => type.Identifier,
            MethodDeclarationSyntax method => method.Identifier,
            ConstructorDeclarationSyntax method => method.Identifier,
            PropertyDeclarationSyntax property => property.Identifier,
            EventDeclarationSyntax item => item.Identifier,
            EnumMemberDeclarationSyntax item => item.Identifier,
            VariableDeclaratorSyntax { Parent.Parent: BaseFieldDeclarationSyntax } field => field.Identifier,
            _ => default,
        };
        if (token.RawKind == 0 || token.IsMissing || model.GetDeclaredSymbol(node) is not { } symbol)
            return null;
        var span = Position(node.SyntaxTree, token.Span);
        return new(Key(node.SyntaxTree, node.SpanStart), symbol.Name,
            symbol.ToDisplayString(SymbolDisplayFormat.CSharpErrorMessageFormat), span,
            symbol.DeclaredAccessibility == Accessibility.NotApplicable ? null : Public(symbol),
            node is BaseMethodDeclarationSyntax { Body: not null } && !node.ContainsDiagnostics
                ? Position(node.SyntaxTree, node.Span) : null);
    }

    static bool Public(ISymbol symbol) =>
        symbol.DeclaredAccessibility == Accessibility.Public
        && (symbol.ContainingType is null || Public(symbol.ContainingType));

    static Dependency? Reference(SemanticModel model, SyntaxNode node)
    {
        SyntaxNode expression = node;
        string relationship;
        switch (node)
        {
            case InvocationExpressionSyntax:
            case ObjectCreationExpressionSyntax:
            case ImplicitObjectCreationExpressionSyntax:
                relationship = "CALL";
                break;
            case BaseTypeSyntax baseType:
                expression = baseType.Type;
                relationship = "INHERIT";
                break;
            case UsingDirectiveSyntax { NamespaceOrType: { } imported }:
                expression = imported;
                relationship = "IMPORT";
                break;
            case SimpleNameSyntax name when !IsCallTarget(name):
                if (model.GetSymbolInfo(name).Symbol is not (IFieldSymbol or IPropertySymbol or IEventSymbol))
                    return null;
                SyntaxNode operand = name.Parent is MemberAccessExpressionSyntax member && member.Name == name
                    ? member : name;
                relationship = operand.Parent is AssignmentExpressionSyntax assignment && assignment.Left == operand
                    ? "WRITE" : "READ";
                break;
            default:
                return null;
        }
        var info = model.GetSymbolInfo(expression);
        var symbol = info.Symbol is IMethodSymbol { ReducedFrom: { } reduced } ? reduced : info.Symbol;
        var target = DeclaredKey(symbol?.OriginalDefinition);
        var owner = DeclaredKey(model.GetEnclosingSymbol(node.SpanStart));
        var dynamic = relationship == "CALL"
            && model.GetOperation(node) is IDynamicInvocationOperation or IDynamicObjectCreationOperation;
        var reason = target is not null ? null
            : dynamic ? "DYNAMIC_REFERENCE"
            : info.CandidateReason != CandidateReason.None ? $"ROSLYN_{info.CandidateReason}"
            : info.Symbol is null || info.Symbol is IErrorTypeSymbol ? "UNRESOLVED_REFERENCE"
            : "OUTSIDE_OBSERVED_SOURCE";
        return new(owner, target, relationship, reason, Position(node.SyntaxTree, node.Span));
    }

    static bool IsCallTarget(SimpleNameSyntax name)
    {
        var expression = name.Parent is MemberAccessExpressionSyntax member && member.Name == name
            ? (SyntaxNode)member : name;
        return expression.Parent is InvocationExpressionSyntax call && call.Expression == expression;
    }

    static string? DeclaredKey(ISymbol? symbol)
    {
        var declarations = symbol?.DeclaringSyntaxReferences;
        if (declarations is { Length: 1 })
        {
            var syntax = declarations.Value[0];
            return Key(syntax.SyntaxTree, syntax.Span.Start);
        }
        return null;
    }

    static string Key(SyntaxTree tree, int offset) => $"{tree.FilePath}:{offset}";

    public static int[] Position(SyntaxTree tree, TextSpan span)
    {
        var range = tree.GetLineSpan(span);
        return [range.StartLinePosition.Line + 1, range.StartLinePosition.Character + 1,
            range.EndLinePosition.Line + 1, range.EndLinePosition.Character + 1];
    }
}
