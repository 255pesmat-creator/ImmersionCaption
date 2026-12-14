"""Build the optional Japanese component from the pinned Windows x64 wheel."""
from pathlib import Path
from zipfile import ZipFile
import hashlib
import sys


def package(wheel, destination):
    with open(wheel, "rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != "c3c033fae4ef69311885781191bf213662e56f19ec415736e05b26f60a20e5d6":
            raise ValueError("Expected pyopenjtalk-plus 0.4.1.post10 cp312 win_amd64")
    target = Path(destination) / "components/ja/voice"
    with ZipFile(wheel) as archive:
        for name in archive.namelist():
            if (name.startswith(("pyopenjtalk/dictionary/", "pyopenjtalk/htsvoice/"))
                    or name.endswith((".dll", ".pyd", "LICENSE.md"))
                    or name in {"pyopenjtalk/types.py", "pyopenjtalk/tsqyomi/types.py",
                                "pyopenjtalk/_kana_utils.py", "pyopenjtalk/_known_symbols.py"}):
                archive.extract(name, target)
    for folder in ("pyopenjtalk", "pyopenjtalk/tsqyomi"):
        (target / folder / "__init__.py").touch()


if __name__ == "__main__":
    package(*sys.argv[1:])
