"""Enforce dependency boundaries without relying on a fixed list of module names."""

import ast
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "app"


def imported_modules(tree: ast.AST) -> set[str]:
    modules = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module)
            modules.update(f"{node.module}.{alias.name}" for alias in node.names)
    return modules


class ArchitectureTests(unittest.TestCase):
    def test_layers_do_not_import_outward_dependencies(self):
        forbidden = {
            "domain": (
                "app.api",
                "app.bootstrap",
                "app.contracts",
                "app.controllers",
                "app.lib",
                "app.main",
                "app.models",
                "app.repositories",
                "app.schemas",
                "app.services",
                "app.settings",
                "asyncio",
                "fastapi",
                "sqlalchemy",
                "asyncpg",
                "httpx",
                "openai",
            ),
            "contracts": (
                "app.api",
                "app.bootstrap",
                "app.controllers",
                "app.lib",
                "app.main",
                "app.models",
                "app.repositories",
                "app.schemas",
                "app.services",
                "app.settings",
                "fastapi",
                "sqlalchemy",
                "asyncpg",
                "httpx",
                "openai",
            ),
            "services": (
                "app.api",
                "app.bootstrap",
                "app.controllers",
                "app.main",
                "app.models",
                "app.schemas",
                "fastapi",
                "sqlalchemy",
                "asyncpg",
                "httpx",
                "openai",
            ),
            "repositories": (
                "app.api",
                "app.bootstrap",
                "app.controllers",
                "app.main",
                "app.schemas",
                "app.services",
                "fastapi",
                "httpx",
                "openai",
            ),
            "lib": ("app.api", "app.bootstrap", "app.controllers", "app.main", "app.schemas", "app.services"),
        }
        for layer, prefixes in forbidden.items():
            for path in sorted((APP / layer).rglob("*.py")):
                with self.subTest(module=str(path.relative_to(APP))):
                    imports = imported_modules(ast.parse(path.read_text()))
                    violations = [
                        name
                        for name in imports
                        if any(name == prefix or name.startswith(prefix + ".") for prefix in prefixes)
                    ]
                    self.assertEqual(violations, [])

    def test_application_has_no_wildcard_imports(self):
        for path in APP.rglob("*.py"):
            with self.subTest(module=str(path.relative_to(APP))):
                for node in ast.walk(ast.parse(path.read_text())):
                    if isinstance(node, ast.ImportFrom):
                        self.assertNotIn("*", [alias.name for alias in node.names])

    def test_application_import_graph_has_no_cycles(self):
        modules = {
            "app." + ".".join(path.relative_to(APP).with_suffix("").parts): path for path in APP.rglob("*.py")
        }
        graph = {
            name: imported_modules(ast.parse(path.read_text())) & modules.keys()
            for name, path in modules.items()
        }
        visited = set()

        def visit(name, stack):
            self.assertNotIn(name, stack, " -> ".join([*stack, name]))
            if name in visited:
                return
            for dependency in graph[name]:
                visit(dependency, [*stack, name])
            visited.add(name)

        for name in graph:
            visit(name, [])
