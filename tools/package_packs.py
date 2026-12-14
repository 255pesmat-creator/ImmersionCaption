"""Assemble a distributable pack without rebuilding or starting the app."""
from importlib.util import find_spec
from pathlib import Path
import json
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]


def package(code, destination):
    if not code.isidentifier():
        raise ValueError(code)
    source = ROOT / "packs" / code
    recipe = json.loads((source / "pack.json").read_text("utf8"))
    target = Path(destination) / "packs" / code
    if target.resolve() == source.resolve():
        raise ValueError("Choose a build directory outside the source pack")
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc")
    shutil.copytree(source, target, ignore=ignore, dirs_exist_ok=True)
    for library in recipe.get("dependencies", []):
        spec = find_spec(library)
        if not spec or not spec.origin:
            raise ImportError(library)
        folder = Path(spec.origin).parent
        shutil.copytree(folder, target / "vendor" / library, ignore=ignore, dirs_exist_ok=True)
        for info in folder.parent.glob(library + "-*.dist-info"):
            shutil.copytree(info, target / "vendor" / info.name, dirs_exist_ok=True)
    for filename in recipe.get("dictionaries", []):
        shutil.copy2(ROOT / "dictionaries" / filename, target / filename)
    shutil.copy2(ROOT / "THIRD_PARTY_NOTICES.md", target)
    shutil.copy2(ROOT / "LICENSE", target)
    print("Pack ready", target)


if __name__ == "__main__":
    package(sys.argv[1], sys.argv[2])
