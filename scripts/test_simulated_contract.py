"""Static checks for the two approved memory fixture identities. Never import the examples."""
import ast
from pathlib import Path
import unittest

EXAMPLES = Path(__file__).resolve().parents[1] / "examples/simulated-workflow"


def declared_fixtures(module):
    for func in module.body:
        if not isinstance(func, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for decorator in func.decorator_list:
            target = decorator.func if isinstance(decorator, ast.Call) else decorator
            if ast.unparse(target) not in {"fixture", "pytest.fixture"}:
                continue
            options = {kw.arg: kw.value for kw in getattr(decorator, "keywords", [])}
            name = ast.literal_eval(options["name"]) if "name" in options else func.name
            scope = ast.literal_eval(options["scope"]) if "scope" in options else "function"
            yield name, scope


class SimulatedContractTests(unittest.TestCase):
    def test_only_conftest_defines_the_injected_memory_fixtures(self):
        approved = {"memory_device", "memory_service"}
        fixture_source = ast.parse((EXAMPLES / "conftest.py").read_text(encoding="utf-8"))
        self.assertCountEqual(declared_fixtures(fixture_source), [(name, "function") for name in approved])
        for path in EXAMPLES.glob("test_*.py"):
            with self.subTest(module=path.name):
                module = ast.parse(path.read_text(encoding="utf-8"))
                self.assertFalse(approved.intersection(name for name, _ in declared_fixtures(module)))
                expected = "memory_service" if path.name.startswith("test_service_") else "memory_device"
                tests = [node for node in module.body if isinstance(node, ast.FunctionDef)
                         and node.name.startswith("test_")]
                self.assertTrue(tests)
                for func in tests:
                    self.assertIn(expected, [arg.arg for arg in func.args.args])

    def test_local_override_including_alias_is_visible(self):
        for source in ("@pytest.fixture(scope='function')\ndef memory_device(): pass",
                       "@pytest.fixture(name='memory_device')\ndef replacement(): pass"):
            self.assertEqual(list(declared_fixtures(ast.parse(source))), [("memory_device", "function")])
