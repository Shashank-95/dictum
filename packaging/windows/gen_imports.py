"""
Prints every module Dictum's Windows code imports that is not Dictum's own,
one per line, for PyInstaller's hiddenimports. The app code itself is not
frozen into the program (it ships as plain files so signed updates can
replace it), so PyInstaller would otherwise not see what it needs.
"""
import ast
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from files import ALL, OWN_MODULES, ROOT  # noqa: E402

found = set()
for rel in ALL:
    tree = ast.parse(open(os.path.join(ROOT, rel), encoding="utf-8").read())
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            found.add(node.module)
            found.update(f"{node.module}.{a.name}" for a in node.names)
# comtypes.gen.* is generated at run time from Windows' own type libraries.
mods = sorted(m for m in found if m.split(".")[0] not in OWN_MODULES and not m.startswith("comtypes.gen"))
print("\n".join(mods))
