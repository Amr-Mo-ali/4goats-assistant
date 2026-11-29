"""Enforce the modular monolith's explicit import graph using the existing Python toolchain."""

import ast
import importlib.util
import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

PREFIX = "fourgoats_assistant"
BUSINESS = PREFIX + ".modules."
SDK = {
    "fastapi",
    "uvicorn",
    "psycopg",
    "groq",
    "httpx",
    "langfuse",
    "opentelemetry",
    "torch",
    "sentence_transformers",
    "requests",
}
PUBLIC = {"contracts", "ports", "api"}
ALLOWED = {"knowledge": set(), "retrieval": {"knowledge"}, "answering": {"knowledge", "retrieval"}}
COMPATIBILITY = {
    "answer_cli",
    "answer_contracts",
    "answer_rendering",
    "api",
    "chunk_ingestion",
    "chunk_read_budget",
    "document_artifact",
    "document_chunking",
    "document_eligibility",
    "document_metadata",
    "domain.identity",
    "domain.publication",
    "domain.documents.metadata",
    "domain.documents.artifact",
    "domain.documents.eligibility",
    "application.publication.service",
    "application.retrieval.contracts",
    "application.retrieval.guarded",
    "application.retrieval.provenance",
    "grounded_answer",
    "groq_generation",
    "langfuse_tracing",
    "lexical_retrieval",
    "local_embeddings",
    "postgres_catalog",
    "postgres_chunks",
    "postgres_schema",
    "publication",
    "publication_catalog",
    "search_analysis",
    "semantic_retrieval",
    "settings",
    "telemetry",
    "tracing_composition",
}
COMPATIBILITY = {PREFIX + "." + name for name in COMPATIBILITY}


@dataclass(frozen=True)
class Import:
    source: str
    target: str
    symbol: str = ""
    line: int = 0


def owner(module: str) -> str:
    return module.removeprefix(BUSINESS).split(".")[0] if module.startswith(BUSINESS) else ""


def imports(module: str, text: str, modules: set[str], *, package: bool = False) -> list[Import]:
    result: list[Import] = []
    base = module if package else module.rpartition(".")[0]
    tree = ast.parse(text)
    dynamic_names = {"__import__"} | {
        item.asname or item.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module == "importlib"
        for item in node.names
        if item.name == "import_module"
    }
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            result.extend(Import(module, item.name, line=node.lineno) for item in node.names)
        elif isinstance(node, ast.ImportFrom):
            target = node.module or ""
            if node.level:
                target = importlib.util.resolve_name("." * node.level + target, base)
            for item in node.names:
                child = target + "." + item.name
                result.append(
                    Import(
                        module,
                        child if child in modules else target,
                        "" if child in modules else item.name,
                        node.lineno,
                    )
                )
        elif isinstance(node, ast.Call) and (
            isinstance(node.func, ast.Attribute)
            and node.func.attr == "import_module"
            or isinstance(node.func, ast.Name)
            and node.func.id in dynamic_names
        ):
            value = node.args[0] if node.args else None
            target = (
                value.value
                if isinstance(value, ast.Constant) and isinstance(value.value, str)
                else "<dynamic>"
            )
            if target.startswith("."):
                package_arg = (
                    node.args[1]
                    if len(node.args) > 1
                    else next((k.value for k in node.keywords if k.arg == "package"), None)
                )
                target = (
                    importlib.util.resolve_name(target, package_arg.value)
                    if (
                        isinstance(package_arg, ast.Constant) and isinstance(package_arg.value, str)
                    )
                    else "<dynamic>"
                )
            result.append(Import(module, target, line=node.lineno))
    return result


def exports(
    sources: Mapping[str, str], packages: set[str] | None = None
) -> dict[tuple[str, str], tuple[str, str]]:
    result: dict[tuple[str, str], tuple[str, str]] = {}
    for module, text in sources.items():
        base = module if module in (packages or set()) else module.rpartition(".")[0]
        for node in ast.parse(text).body:
            if isinstance(node, ast.ImportFrom):
                target = node.module or ""
                if node.level:
                    target = importlib.util.resolve_name("." * node.level + target, base)
                for item in node.names:
                    result[module, item.asname or item.name] = (target, item.name)
            elif isinstance(node, ast.Assign) and isinstance(node.value, ast.Name):
                for name in node.targets:
                    if isinstance(name, ast.Name):
                        result[module, name.id] = (module, node.value.id)
    return result


def origin(
    module: str, symbol: str, aliases: Mapping[tuple[str, str], tuple[str, str]]
) -> tuple[str, str]:
    seen = set()
    while (module, symbol) in aliases and (module, symbol) not in seen:
        seen.add((module, symbol))
        module, symbol = aliases[module, symbol]
    return module, symbol


def cycles(graph: Mapping[str, set[str]]) -> list[str]:
    visited: set[str] = set()
    active: list[str] = []
    findings = []

    def visit(node: str) -> None:
        if node in active:
            findings.append("import cycle: " + " -> ".join(active[active.index(node) :] + [node]))
            return
        if node in visited:
            return
        active.append(node)
        for target in sorted(graph.get(node, set())):
            visit(target)
        active.pop()
        visited.add(node)

    for node in sorted(graph):
        visit(node)
    return findings


def violations(sources: Mapping[str, str], packages: set[str] | None = None) -> list[str]:
    modules = set(sources)
    aliases = exports(sources, packages)
    edges = [
        edge
        for module, text in sources.items()
        for edge in imports(module, text, modules, package=module in (packages or set()))
    ]
    graph: dict[str, set[str]] = {module: set() for module in modules}
    result = []
    for edge in edges:
        source, target = edge.source, edge.target
        if target in modules:
            graph[source].add(target)
        own, other = owner(source), owner(target)
        location = f"{source}:{edge.line}"
        issue = ""
        if source in COMPATIBILITY or source == PREFIX:
            continue
        if target == "<dynamic>":
            issue = "unresolved dynamic import"
        elif own:
            if other and other != own:
                surface = target.removeprefix(BUSINESS).split(".")[1:]
                if other not in ALLOWED.get(own, set()):
                    issue = "forbidden business dependency"
                elif len(surface) != 1 or surface[0] not in PUBLIC:
                    issue = "cross-module implementation import"
                defining_module, symbol = origin(target, edge.symbol, aliases)
                if target == BUSINESS + "knowledge.ports" and edge.symbol != "GuardedChunkReader":
                    issue = "raw knowledge storage port outside knowledge"
                if defining_module == BUSINESS + "knowledge.ports" and symbol in {
                    "PublicationCatalog",
                    "ChunkSetStorage",
                }:
                    issue = "raw knowledge storage port outside knowledge"
            elif (
                target.startswith(PREFIX + ".")
                and not other
                and not (
                    target.startswith(PREFIX + ".shared.")
                    or target == PREFIX + ".observability.contracts"
                )
            ):
                issue = "business import bypasses public interface"
            if "._application." in source and "._adapters." in target:
                issue = "application imports concrete adapter"
            if (
                "._domain." in source
                and target.startswith(PREFIX + ".")
                and not (
                    target.startswith(BUSINESS + own + "._domain.")
                    or target == BUSINESS + own + ".provenance"
                    or target.startswith(PREFIX + ".shared.")
                )
            ):
                issue = "domain imports outside pure owned policy"
        elif source.startswith(PREFIX + ".observability.") and target.startswith(PREFIX + "."):
            if not target.startswith(PREFIX + ".observability."):
                issue = "observability depends on business or bootstrap"
            elif "._adapters." in target and "._adapters." not in source:
                issue = "observability depends on business or bootstrap"
        elif source.startswith(PREFIX + ".shared.") and target.startswith(PREFIX + "."):
            if not target.startswith(PREFIX + ".shared."):
                issue = "shared code depends on its consumers"
        elif (
            source.startswith(PREFIX + ".entrypoints.")
            and target.startswith(PREFIX + ".")
            and "._" in target
        ):
            issue = "entry point constructs module internals"
        if target.split(".")[0] in SDK and "._adapters." not in source:
            if not (
                source.startswith(PREFIX + ".entrypoints.") and target.split(".")[0] == "fastapi"
            ):
                issue = "optional/concrete SDK outside adapter or transport"
        if issue:
            result.append(location + ": " + issue + " -> " + target)
    # Public data surfaces may not pull implementations in through re-exports or type-only imports.
    for start in sorted(modules):
        if owner(start) and start.rsplit(".", 1)[-1] in {"contracts", "ports", "errors"}:
            pending = list(graph[start])
            seen = set()
            while pending:
                node = pending.pop()
                if node in seen:
                    continue
                seen.add(node)
                if any(
                    part in node
                    for part in (
                        "._application.",
                        "._adapters.",
                        ".bootstrap.",
                        ".entrypoints.",
                        ".observability.",
                    )
                ):
                    result.append(start + ": public contract loads implementation -> " + node)
                pending.extend(graph.get(node, set()))
    for module, text in sources.items():
        if owner(module) and owner(module) not in ALLOWED:
            result.append(module + ": unknown business module")
        tree = ast.parse(text)
        if module in COMPATIBILITY:
            for syntax in tree.body:
                if not isinstance(syntax, (ast.ImportFrom, ast.Expr, ast.Assign, ast.If)):
                    result.append(module + ": compatibility facade contains implementation")
                if isinstance(syntax, ast.Assign) and not isinstance(syntax.value, ast.Name):
                    result.append(module + ": compatibility facade constructs state")
                if isinstance(syntax, ast.If) and "__name__" not in ast.unparse(syntax.test):
                    result.append(module + ": compatibility facade contains policy")
        if module in (packages or set()) and module != PREFIX:
            if any(
                not isinstance(syntax, ast.Expr) or not isinstance(syntax.value, ast.Constant)
                for syntax in tree.body
            ):
                result.append(module + ": package initializer eagerly loads code")
    result.extend(cycles(graph))
    return sorted(set(result))


def project_sources(root: Path) -> tuple[dict[str, str], set[str]]:
    sources = {}
    packages = set()
    for path in (root / "src" / PREFIX).rglob("*.py"):
        parts = path.relative_to(root / "src").with_suffix("").parts
        module = ".".join(parts[:-1] if parts[-1] == "__init__" else parts)
        sources[module] = path.read_text(encoding="utf-8")
        if parts[-1] == "__init__":
            packages.add(module)
    return sources, packages


def check(root: Path) -> list[str]:
    sources, packages = project_sources(root)
    result = violations(sources, packages)
    exceptions_path = root / "tests/architecture_import_exceptions.json"
    exceptions: dict[str, list[str]] = json.loads(exceptions_path.read_text(encoding="utf-8"))
    used: dict[str, set[str]] = {}
    compatibility_tests = {
        "tests/test_domain_ownership.py",
        "tests/test_retrieval_contracts.py",
        "tests/test_architecture.py",
    }
    for directory in ("scripts", "tests", "examples"):
        for path in (root / directory).rglob("*.py"):
            relative = path.relative_to(root).as_posix()
            for edge in imports(relative, path.read_text(encoding="utf-8"), set(sources)):
                if "._" in edge.target and edge.target.startswith(PREFIX + "."):
                    used.setdefault(relative, set()).add(edge.target)
                    if edge.target not in exceptions.get(relative, []):
                        result.append(relative + ": unapproved white-box import -> " + edge.target)
                if edge.target in COMPATIBILITY and relative not in compatibility_tests:
                    result.append(relative + ": legacy facade import -> " + edge.target)
    for exception_path, targets in exceptions.items():
        for target in targets:
            if target not in used.get(exception_path, set()):
                result.append(exception_path + ": stale import exception -> " + target)
    return sorted(set(result))


def main() -> int:
    findings = check(Path(__file__).resolve().parents[1])
    if findings:
        print("\n".join(findings))
        return 1
    print("Architecture imports, public contracts and dependency cycles: passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
