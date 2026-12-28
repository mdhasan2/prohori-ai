"""Architecture tests for the independent domain layer."""

import ast
import sys
from importlib.util import resolve_name
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[3]

PACKAGE_ROOT = PROJECT_ROOT / "src"

DOMAIN_ROOT = PACKAGE_ROOT / "prohori_ai" / "domain"

ALLOWED_EXTERNAL_ROOTS = frozenset(
    {
        "pydantic",
    }
)

FORBIDDEN_STDLIB_ROOTS = frozenset(
    {
        "socket",
        "subprocess",
        "sqlite3",
        "http",
        "urllib",
        "ftplib",
        "smtplib",
        "ssl",
        "multiprocessing",
        "importlib",
    }
)


def is_allowed_import(module: str) -> bool:
    """Determine whether a module is a permitted domain dependency."""
    if module == "prohori_ai.domain":
        return True

    if module.startswith("prohori_ai.domain."):
        return True

    root = module.split(".", maxsplit=1)[0]

    if root in FORBIDDEN_STDLIB_ROOTS:
        return False

    return root in sys.stdlib_module_names or root in ALLOWED_EXTERNAL_ROOTS


def package_for_file(path: Path) -> str:
    """Determine the package containing a Python source file."""
    relative = path.relative_to(PACKAGE_ROOT)

    return ".".join(relative.parent.parts)


def imported_modules(
    node: ast.Import | ast.ImportFrom,
    package: str,
) -> tuple[str, ...]:
    """Resolve absolute and relative import dependencies."""
    if isinstance(node, ast.Import):
        return tuple(alias.name for alias in node.names)

    if node.level == 0:
        if node.module is None:
            return ()

        return (node.module,)

    relative_name = "." * node.level + (node.module or "")

    resolved = resolve_name(
        relative_name,
        package,
    )

    if node.module is None:
        return tuple(f"{resolved}.{alias.name}" for alias in node.names)

    return (resolved,)


def test_domain_source_directory_exists() -> None:
    assert DOMAIN_ROOT.is_dir()

    assert list(DOMAIN_ROOT.rglob("*.py"))


def test_domain_imports_are_independent() -> None:
    violations: list[str] = []

    for path in sorted(DOMAIN_ROOT.rglob("*.py")):
        source = path.read_text(encoding="utf-8")

        tree = ast.parse(
            source,
            filename=str(path),
        )

        package = package_for_file(path)

        for node in ast.walk(tree):
            if not isinstance(node, (ast.Import, ast.ImportFrom)):
                continue

            for module in imported_modules(node, package):
                if is_allowed_import(module):
                    continue

                relative_path = path.relative_to(PROJECT_ROOT)

                violations.append(f"{relative_path}:{node.lineno}: {module}")

    assert not violations, "Forbidden domain dependencies:\n" + "\n".join(violations)


@pytest.mark.parametrize(
    "module",
    [
        "datetime",
        "uuid",
        "typing",
        "collections.abc",
        "types",
        "enum",
        "re",
        "pydantic",
        "pydantic.types",
        "prohori_ai.domain.common",
        "prohori_ai.domain.serialization",
    ],
)
def test_allowed_dependencies(module: str) -> None:
    assert is_allowed_import(module)


@pytest.mark.parametrize(
    "module",
    [
        "fastapi",
        "sqlalchemy",
        "langraph",
        "mcp",
        "openai",
        "pydantic_settings",
        "requests",
        "httpx",
        "socket",
        "subprocess",
        "sqlite3",
        "urlib.request",
        "prohori_ai",
        "prohori_ai.application",
        "prohori_ai.infrastructure",
        "prohori_ai.interfaces",
        "prohori_ai.agents",
        "prohori_ai.orchestration",
        "prohori_ai.domain_fake",
    ],
)
def test_forbidden_dependencies(module: str) -> None:
    assert not is_allowed_import(module)


def test_absolute_import_resolution() -> None:
    node = ast.parse("import pydantic").body[0]

    assert isinstance(node, ast.Import)

    assert imported_modules(
        node,
        "prohori_ai.domain",
    ) == ("pydantic",)


def test_relative_domain_import_resolution() -> None:
    node = ast.parse("from .common import DomainModel").body[0]

    assert isinstance(node, ast.ImportFrom)

    assert imported_modules(
        node,
        "prohori_ai.domain",
    ) == ("prohori_ai.domain.common",)


def test_relative_import_cannot_escape_domain() -> None:
    node = ast.parse("from .. import application").body[0]

    assert isinstance(node, ast.ImportFrom)

    modules = imported_modules(
        node,
        "prohori_ai.domain",
    )

    assert modules == ("prohori_ai.application",)

    assert not is_allowed_import(modules[0])
