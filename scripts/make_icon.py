"""Create the Windows icon used by the PyInstaller build."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from packit.images import make_default_icon
from packit.theme import COLORS

ICON_SIZES = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]


def main() -> None:
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "build" / "PackIt.ico"
    target.parent.mkdir(parents=True, exist_ok=True)
    value = COLORS.primary.lstrip("#")
    rgb = tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))
    image = make_default_icon(rgb).convert("RGBA")
    image.save(target, format="ICO", sizes=ICON_SIZES)
    print(f"Wrote {target} ({target.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
