"""Create the CBR MP3 quality samples from the bundled Dream FLAC."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from packit.audio import MP3_BITRATES_BY_LEVEL, encode_cbr_mp3  # noqa: E402

SOURCE = ROOT / "samples" / "Dreams (Crushed Mix).flac"
OUTPUT_DIR = ROOT / "samples"


def main() -> None:
    if not SOURCE.is_file():
        raise SystemExit(f"Source audio was not found: {SOURCE}")
    for bitrate in MP3_BITRATES_BY_LEVEL:
        target = OUTPUT_DIR / f"{bitrate}.mp3"
        encode_cbr_mp3(SOURCE, target, bitrate)
        print(f"{target.name}: {target.stat().st_size} bytes")


if __name__ == "__main__":
    main()
