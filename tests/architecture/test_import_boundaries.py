"""Enforce the dependency and determinism rules from AGENTS.md (sections 2 and 3).

These are plain AST checks, so they run in milliseconds and need no extra tooling.
"""

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CORE_SRC = ROOT / "packages" / "claims-core" / "src"

# claims_core must stay pure: no repo-internal outward imports and no I/O, clock or randomness.
FORBIDDEN_IN_CORE = (
    "claims_infra",
    "claims_api",
    "claims_worker",
    "core_mock",
    "claims_evals",
    "sqlalchemy",
    "psycopg",
    "httpx",
    "requests",
    "anthropic",
    "openai",
    "google",
    "boto3",
    "fastapi",
    "structlog",
    "os",
    "random",
    "secrets",
)
CLOCK_CALLS = {"now", "today", "utcnow"}

SERVICES = {
    "claims_api": ROOT / "services" / "api" / "src",
    "claims_worker": ROOT / "services" / "worker" / "src",
    "core_mock": ROOT / "services" / "core-mock" / "src",
}

# Provider SDKs may be imported only by the LLM provider adapters (AGENTS.md, rule 8).
INFRA_SRC = ROOT / "packages" / "claims-infra" / "src"
PROVIDER_ADAPTERS = INFRA_SRC / "claims_infra" / "llm" / "providers"
PROVIDER_SDKS = ("anthropic", "openai", "google.genai")
ALL_SOURCES = (CORE_SRC, INFRA_SRC, *SERVICES.values(), ROOT / "evals" / "src")


def _trees(src_dir: Path) -> list[tuple[Path, ast.Module]]:
    return [
        (path, ast.parse(path.read_text(encoding="utf-8"), filename=str(path)))
        for path in sorted(src_dir.rglob("*.py"))
    ]


def _modules_in(tree: ast.Module) -> set[str]:
    """Absolute imports; `from a import b` counts as both `a` and `a.b`."""
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            modules.add(node.module)
            modules.update(f"{node.module}.{alias.name}" for alias in node.names)
    return modules


def _imported_modules(src_dir: Path) -> set[str]:
    return set().union(*(_modules_in(tree) for _, tree in _trees(src_dir)))


def _violations(modules: set[str], forbidden: tuple[str, ...]) -> list[str]:
    return sorted(m for m in modules if m.split(".")[0] in forbidden)


def test_core_has_no_io_or_outward_dependencies() -> None:
    assert _violations(_imported_modules(CORE_SRC), FORBIDDEN_IN_CORE) == []


def test_core_never_reads_the_clock() -> None:
    offenders = [
        f"{path.relative_to(ROOT)}:{node.lineno}"
        for path, tree in _trees(CORE_SRC)
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in CLOCK_CALLS
    ]
    assert offenders == []


def test_services_do_not_import_each_other() -> None:
    for name, src in SERVICES.items():
        others = tuple(other for other in SERVICES if other != name)
        assert _violations(_imported_modules(src), others) == [], f"{name} imports another service"


def test_provider_sdks_are_imported_only_by_the_provider_adapters() -> None:
    offenders = sorted(
        str(path.relative_to(ROOT))
        for src in ALL_SOURCES
        for path, tree in _trees(src)
        if PROVIDER_ADAPTERS not in path.parents
        and any(
            m == sdk or m.startswith(f"{sdk}.") for m in _modules_in(tree) for sdk in PROVIDER_SDKS
        )
    )
    assert offenders == []
