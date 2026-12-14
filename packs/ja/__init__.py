"""Japanese study pack. Native dependencies ship inside the Windows pack."""
import sys
from pathlib import Path

here = Path(__file__).parent
if getattr(sys, "frozen", False):
    for asset in ("jmdict.sqlite3", "vendor/sudachipy/sudachipy.pyd",
                  "vendor/sudachidict_small/resources/system.dic"):
        if not (here / asset).is_file():
            raise ImportError(f"Incomplete Japanese pack: {asset}")
    sys.path.append(str(here / "vendor"))

from .japanese import Japanese

module = Japanese()
