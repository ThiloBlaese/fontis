"""Static checks for Fontis backend & build scripts (syntax, Windows portability, bare excepts, unused imports)."""

import ast
import os
import py_compile
import sys

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACKEND_DIR = os.path.join(ROOT_DIR, "fontis_web", "backend", "fastapi_app")
SCAN_TARGETS = [
    os.path.join(BACKEND_DIR, "main.py"),
    os.path.join(BACKEND_DIR, "desktop_app.py"),
    os.path.join(BACKEND_DIR, "fontis"),
    os.path.join(ROOT_DIR, "build"),
]

UNIX_ONLY_OS_ATTRS = {"getuid", "geteuid", "fork", "killpg", "chown", "uname", "waitpid"}


def collect_py_files():
    files = []
    for target in SCAN_TARGETS:
        if os.path.isfile(target) and target.endswith(".py"):
            files.append(target)
        elif os.path.isdir(target):
            for root, dirs, filenames in os.walk(target):
                dirs[:] = [d for d in dirs if d not in ("venv", "__pycache__", ".pytest_cache")]
                for fn in filenames:
                    if fn.endswith(".py"):
                        files.append(os.path.join(root, fn))
    return sorted(files)


def _is_guarded_os_attr(src_lines, lineno, attr):
    line = src_lines[lineno - 1]
    return f'hasattr(os, "{attr}")' in line or f"hasattr(os, '{attr}')" in line


def check_file(path):
    errors = []
    rel = os.path.relpath(path, ROOT_DIR)
    try:
        py_compile.compile(path, doraise=True)
    except py_compile.PyCompileError as exc:
        errors.append(f"{rel}: compile error: {exc}")
        return errors

    with open(path, "r", encoding="utf-8") as fh:
        src = fh.read()
    src_lines = src.splitlines()
    tree = ast.parse(src, filename=path)

    imported = {}
    used_names = set()

    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler) and node.type is None:
            errors.append(f"{rel}:{node.lineno}: bare 'except:' clause (use 'except Exception:')")
        elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "os":
            if node.attr in UNIX_ONLY_OS_ATTRS and not _is_guarded_os_attr(src_lines, node.lineno, node.attr):
                errors.append(
                    f"{rel}:{node.lineno}: unguarded Unix-only os.{node.attr}() call (breaks Windows)"
                )
        elif isinstance(node, ast.Name):
            used_names.add(node.id)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                name = alias.asname or alias.name.split(".")[0]
                imported[name] = node.lineno
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if alias.name != "*":
                    name = alias.asname or alias.name
                    imported[name] = node.lineno

    if not path.endswith("__init__.py"):
        for name, lineno in imported.items():
            if name not in used_names:
                errors.append(f"{rel}:{lineno}: unused import '{name}'")

    return errors


def main():
    py_files = collect_py_files()
    all_errors = []
    for path in py_files:
        all_errors.extend(check_file(path))

    if all_errors:
        print("Backend static checks FAILED:")
        for err in all_errors:
            print(f"  - {err}")
        sys.exit(1)

    print(f"Backend static checks passed ({len(py_files)} files checked).")


if __name__ == "__main__":
    main()
