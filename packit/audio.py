"""Convert project music to a compatible MP3 for the installer."""

from __future__ import annotations

from pathlib import Path

MP3_SAMPLE_RATE = 44_100
MP3_BITRATE_KBPS = 192


class AudioError(ValueError):
    """A selected music file could not be converted to MP3."""


def _remove_partial(target: Path) -> None:
    try:
        target.unlink(missing_ok=True)
    except OSError:
        pass


def convert_to_mp3(source: Path, target: Path) -> None:
    """Decode source with PyAV (FFmpeg) and write a constant-bitrate MP3."""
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
                options={"b": f"{MP3_BITRATE_KBPS}k"},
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
