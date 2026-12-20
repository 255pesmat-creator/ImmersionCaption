"""Register the unpacked development helper. Use the same allowlist as Setup."""
from pathlib import Path
import sys

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.browser_host import configure, origin


def install():
    configure(True)
    print(origin().split("/")[2])


if __name__ == "__main__":
    install()
