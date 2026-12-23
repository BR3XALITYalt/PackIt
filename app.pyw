"""Double-click launcher for PackIt on Windows.

On Windows, run this file with pythonw.exe (or just double-click it).
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from packit.gui import run

if __name__ == "__main__":
    run()
