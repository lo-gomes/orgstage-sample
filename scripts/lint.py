"""The few rules this repository checks without a package."""
import ast
import pathlib
import sys

bad = []
for folder in sys.argv[1:]:
    for f in sorted(pathlib.Path(folder).rglob("*.py")):
        text = f.read_text()
        for n, line in enumerate(text.split("\n"), 1):
            if "\t" in line or line != line.rstrip() or len(line) > 120:
                bad.append(f"{f}:{n}: a tab, a space at the end, or more than 120 characters")
        tree = ast.parse(text, str(f))
        compile(tree, str(f), "exec")
        used = {x.id for x in ast.walk(tree) if isinstance(x, ast.Name)}
        for x in ast.walk(tree):
            if isinstance(x, (ast.Import, ast.ImportFrom)):
                for a in x.names:
                    name = (a.asname or a.name).split(".")[0]
                    if name not in used and f.name != "__init__.py":
                        bad.append(f"{f}:{x.lineno}: {name} is imported and never used")
print("\n".join(bad) or "lint: nothing found")
sys.exit(bool(bad))
