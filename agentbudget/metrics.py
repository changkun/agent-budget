"""Structural measures of a Python code base. Descriptive only."""
from __future__ import annotations

import ast
import re
from pathlib import Path

BRANCH = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.IfExp, ast.ExceptHandler, ast.comprehension,
          ast.match_case, ast.Assert)
WINDOW = 5            # lines in a duplicated block
COMPLEX = 10          # a function above this cyclomatic complexity counts as complex


def is_test(path: Path) -> bool:
    return any(p in ("test", "tests") for p in path.parts[:-1]) or bool(
        re.match(r"(test_.*|.*_test|conftest)\.py$", path.name))


def complexity(fn: ast.AST) -> int:
    n = 1
    stack = list(ast.iter_child_nodes(fn))
    while stack:
        node = stack.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue                      # nested functions are counted on their own
        if isinstance(node, BRANCH):
            n += 1
        elif isinstance(node, ast.BoolOp):
            n += len(node.values) - 1
        stack.extend(ast.iter_child_nodes(node))
    return n


def measure(root: Path) -> dict:
    code, tests = {}, 0
    for f in sorted(Path(root).rglob("*.py")):
        rel = f.relative_to(root)
        lines = [s for x in f.read_text(encoding="utf-8", errors="replace").splitlines()
                 if (s := x.strip()) and not s.startswith("#")]
        if is_test(rel):
            tests += len(lines)
        else:
            code[f] = lines
    functions = []
    for f in code:
        try:
            tree = ast.parse(f.read_text(encoding="utf-8", errors="replace"))
        except SyntaxError:
            continue
        functions += [(complexity(n), n.end_lineno - n.lineno + 1) for n in ast.walk(tree)
                      if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    seen: dict[tuple, list] = {}
    for f, lines in code.items():
        for i in range(len(lines) - WINDOW + 1):
            seen.setdefault(tuple(lines[i:i + WINDOW]), []).append((f, i))
    dup = {(f, i + k) for places in seen.values() if len(places) > 1
           for f, i in places for k in range(WINDOW)}
    loc = sum(map(len, code.values()))
    total = sum(c for c, _ in functions)
    return {"files": len(code), "loc": loc, "test_loc": tests,
            "max_file": max(map(len, code.values()), default=0),
            "functions": len(functions), "max_function": max((n for _, n in functions), default=0),
            "max_complexity": max((c for c, _ in functions), default=0),
            "complex_share": round(sum(c for c, _ in functions if c > COMPLEX) / total, 4) if total else 0.0,
            "dup_ratio": round(len(dup) / loc, 4) if loc else 0.0}
