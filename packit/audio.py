"""Convert project music to a compatible MP3 for the installer."""

from __future__ import annotations

from pathlib import Path

from .discovery import app_root

MP3_SAMPLE_RATE = 44_100

# Standard MPEG-1 Layer III CBR bitrates at 44.1 kHz.
MP3_CBR_BITRATES_KBPS = (32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320)

# CBR ladder for V0 to V9. On the bundled FLAC, VBR V0 averages about
# 271 kbps and V9 about 87 kbps. CBR MP3 supports only fixed standard rates,
# so these ten distinct rates form the closest regular ladder around that range.
MP3_BITRATES_BY_LEVEL = (320, 256, 224, 192, 160, 128, 112, 96, 80, 64)
MP3_LEVEL_COUNT = len(MP3_BITRATES_BY_LEVEL)
DEFAULT_MP3_LEVEL = 4


class AudioError(ValueError):
    """A selected music file could not be converted to MP3."""


def mp3_bitrate_for_level(level: int) -> int:
    """Return the CBR bitrate in kbps for a V level from 0 to 9."""
    try:
        index = int(level)
    except (TypeError, ValueError) as exc:
        raise AudioError(f"MP3 V level must be a number from 0 to {MP3_LEVEL_COUNT - 1}.") from exc
    if not 0 <= index < MP3_LEVEL_COUNT:
        raise AudioError(f"MP3 V level must be from 0 to {MP3_LEVEL_COUNT - 1}.")
    return MP3_BITRATES_BY_LEVEL[index]


def sample_path_for_level(level: int) -> Path:
    """Return the bundled quality sample for a V level."""
    return app_root() / "samples" / f"{mp3_bitrate_for_level(level)}.mp3"


def _remove_partial(target: Path) -> None:
    try:
        target.unlink(missing_ok=True)
    except OSError:
        pass


def _encode_mp3(source: Path, target: Path, options: dict[str, str]) -> None:
    try:
        import av
    except ImportError as exc:
        raise AudioError(
            "Music conversion needs the 'av' package. Install the project requirements."
        ) from exc

    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    container = None
    try:
        container = av.open(str(source), mode="r")
        stream = next((item for item in container.streams.audio), None)
        if stream is None:
            raise AudioError("The music file has no audio track.")
        resampler = av.AudioResampler(format="s16p", layout="stereo", rate=MP3_SAMPLE_RATE)
        with av.open(str(target), mode="w", format="mp3") as output:
            out_stream = output.add_stream(
                "libmp3lame",
                rate=MP3_SAMPLE_RATE,
                layout="stereo",
                options=options,
            )
            for frame in container.decode(stream):
                for resampled in resampler.resample(frame):
                    for packet in out_stream.encode(resampled):
                        output.mux(packet)
            for resampled in resampler.resample(None):
                for packet in out_stream.encode(resampled):
                    output.mux(packet)
            for packet in out_stream.encode(None):
                output.mux(packet)
    except AudioError:
        _remove_partial(target)
        raise
    except Exception as exc:
        _remove_partial(target)
        raise AudioError(
            f"Could not convert the music file to MP3. Check that it is a valid audio file. ({exc})"
        ) from exc
    finally:
        if container is not None:
            container.close()


def encode_cbr_mp3(source: Path, target: Path, bitrate_kbps: int) -> None:
    """Encode source as stereo 44.1 kHz CBR MP3 at a standard bitrate."""
    try:
        bitrate = int(bitrate_kbps)
    except (TypeError, ValueError) as exc:
        raise AudioError(f"Unsupported MP3 CBR bitrate: {bitrate_kbps}.") from exc
    if bitrate not in MP3_CBR_BITRATES_KBPS:
        raise AudioError(f"Unsupported MP3 CBR bitrate: {bitrate_kbps} kbps.")
    _encode_mp3(Path(source), Path(target), {"b": f"{bitrate}k"})


def convert_to_mp3(source: Path, target: Path, *, level: int = DEFAULT_MP3_LEVEL) -> None:
    """Decode source with PyAV and write CBR MP3 at the selected V level."""
    encode_cbr_mp3(source, target, mp3_bitrate_for_level(level))
