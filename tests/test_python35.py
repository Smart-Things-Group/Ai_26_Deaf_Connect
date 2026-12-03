"""Kiểm tra TĨNH mã client cho Python 3.5. Không thay thế việc chạy thật trên Python 3.5/ARM."""
import ast
import io
import tokenize
import unittest
from pathlib import Path

CLIENT = Path(__file__).resolve().parents[1] / "yanshee_client"
NEW_MODULES = {"dataclasses", "secrets", "contextvars", "zoneinfo", "graphlib", "tomllib"}
NEW_NAMES = {"ModuleNotFoundError", "breakpoint", "aiter", "anext"}
NEW_KEYWORDS = {"capture_output", "text", "encoding", "missing_ok", "dirs_exist_ok"}
NEW_ATTRIBUTES = {"monotonic_ns", "time_ns", "perf_counter_ns", "removeprefix", "removesuffix",
                  "ThreadingHTTPServer", "SimpleQueue", "get_running_loop", "fromisoformat"}


def problems(source, name="<test>"):
    found = []

    def add(node, message):
        found.append("%s:%d %s" % (name, getattr(node, "lineno", 0), message))

    try:
        tree = ast.parse(source, name, feature_version=(3, 5))
    except SyntaxError as exc:
        return ["%s:%s %s" % (name, exc.lineno, exc.msg)]
    new_syntax = (ast.JoinedStr, ast.AnnAssign, ast.NamedExpr, ast.Match)
    for node in ast.walk(tree):
        if isinstance(node, new_syntax):
            add(node, "syntax newer than 3.5: " + type(node).__name__)
        elif isinstance(node, ast.arguments) and node.posonlyargs:
            add(node, "positional-only arguments")
        elif isinstance(node, ast.comprehension) and node.is_async:
            add(node, "async comprehension")
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            names = [a.name for a in node.names] + [getattr(node, "module", None) or ""]
            for module in names:
                if module.split(".")[0] in NEW_MODULES:
                    add(node, "module " + module)
        elif isinstance(node, ast.Name) and node.id in NEW_NAMES:
            add(node, "name " + node.id)
        elif isinstance(node, ast.Attribute) and node.attr in NEW_ATTRIBUTES:
            add(node, "attribute " + node.attr)
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            owner = getattr(node.func.value, "id", "")
            for keyword in node.keywords:
                if owner in ("subprocess", "os", "shutil") and keyword.arg in NEW_KEYWORDS:
                    add(node, "%s.%s(%s=)" % (owner, node.func.attr, keyword.arg))
            # json.loads nhận bytes chỉ từ 3.6, nên client phải decode rõ ràng.
            if owner == "json" and node.func.attr == "loads":
                value = node.args[0]
                if not (isinstance(value, ast.Call) and getattr(value.func, "attr", "") == "decode"):
                    add(node, "json.loads without explicit .decode()")
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            header = ast.get_source_segment(source, node).split("):")[0].rstrip()
            if (node.args.vararg or node.args.kwarg) and header.endswith(","):
                add(node, "trailing comma after *args/**kwargs")
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type == tokenize.NUMBER and "_" in token.string:
            found.append("%s:%d underscore in number" % (name, token.start[0]))
    return found


class Python35Test(unittest.TestCase):
    def test_checker_detects_newer_features(self):
        for source in ("x = f'{1}'", "x: int = 1", "x = 1_000", "import secrets", "if (n := 1): pass",
                       "import subprocess\nsubprocess.run([], capture_output=True)",
                       "import json\njson.loads(data)", "try:\n    pass\nexcept ModuleNotFoundError:\n    pass",
                       "def f(*args,):\n    pass"):
            self.assertTrue(problems(source), source)

    def test_client_source_is_python35_compatible(self):
        files = sorted(CLIENT.glob("*.py"))
        self.assertGreaterEqual(len(files), 7)
        found = [p for f in files for p in problems(f.read_text(encoding="utf-8"), f.name)]
        self.assertEqual(found, [])


if __name__ == "__main__":
    unittest.main()
