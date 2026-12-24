from fractions import Fraction
from pathlib import Path

import av
import pytest

from packit.audio import (
    DEFAULT_MP3_LEVEL,
    MP3_LEVEL_COUNT,
    MP3_SAMPLE_RATE,
    AudioError,
    convert_to_mp3,
    encode_cbr_mp3,
    mp3_bitrate_for_level,
    sample_path_for_level,
)


def write_tone(path: Path, codec: str, layout: str = "mono", rate: int = 48000) -> None:
    samples = 960 if codec == "libopus" else 1024
    tone = b"".join(
        int(8000 * ((index % 100) - 50) / 50).to_bytes(2, "little", signed=True)
        for index in range(samples)
    )
    with av.open(str(path), mode="w") as output:
        stream = output.add_stream(codec, rate=rate, layout=layout)
        for index in range(8):
            frame = av.AudioFrame(format="s16p", layout=layout, samples=samples)
            frame.sample_rate = rate
            frame.pts = index * samples
            frame.time_base = Fraction(1, rate)
            for plane in frame.planes:
                plane.update(tone)
            for packet in stream.encode(frame):
                output.mux(packet)
        for packet in stream.encode(None):
            output.mux(packet)


def mp3_frame_bitrates(data: bytes) -> tuple[int, set[int]]:
    rates_by_index = (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 0)
    samples_by_index = (44100, 48000, 32000, 0)
    bitrates: set[int] = set()
    frames = 0
    index = 0
    while index <= len(data) - 4:
        if (
            data[index] == 0xFF
            and (data[index + 1] & 0xE0) == 0xE0
            and ((data[index + 1] >> 1) & 3) == 1
            and ((data[index + 1] >> 3) & 3) == 3
        ):
            b2 = data[index + 2]
            bitrate = rates_by_index[(b2 >> 4) & 15] * 1000
            sample_rate = samples_by_index[(b2 >> 2) & 3]
            padding = (b2 >> 1) & 1
            if bitrate and sample_rate:
                bitrates.add(bitrate)
                frames += 1
                index += (144 * bitrate // sample_rate) + padding
                continue
        index += 1
    return frames, bitrates


@pytest.mark.parametrize(
    ("extension", "codec"),
    [
        ("ogg", "libopus"),
        ("flac", "flac"),
        ("wav", "pcm_s16le"),
        ("m4a", "aac"),
    ],
)
def test_common_audio_formats_become_cbr_mp3(tmp_path, extension, codec):
    source = tmp_path / f"tune.{extension}"
    write_tone(source, codec)
    target = tmp_path / "stage" / "music.mp3"

    convert_to_mp3(source, target)

    expected_bitrate = mp3_bitrate_for_level(DEFAULT_MP3_LEVEL)
    assert target.is_file()
    with av.open(str(target), mode="r") as container:
        stream = container.streams.audio[0]
        assert stream.codec_context.name.startswith("mp3")
        assert stream.codec_context.sample_rate == MP3_SAMPLE_RATE
        assert stream.codec_context.layout.name == "stereo"
        assert stream.codec_context.bit_rate == expected_bitrate * 1000
    data = target.read_bytes()
    frames, bitrates = mp3_frame_bitrates(data)
    assert frames > 0
    assert bitrates == {expected_bitrate * 1000}
    assert b"Info" in data
    assert b"Xing" not in data


def test_v_levels_map_to_regular_cbr_bitrates():
    assert MP3_LEVEL_COUNT == 10
    assert DEFAULT_MP3_LEVEL == 4
    assert [mp3_bitrate_for_level(level) for level in range(MP3_LEVEL_COUNT)] == [
        320, 256, 224, 192, 160, 128, 112, 96, 80, 64,
    ]
    assert sample_path_for_level(4).name == "160.mp3"
    assert sample_path_for_level(0).name == "320.mp3"
    assert sample_path_for_level(9).name == "64.mp3"


def test_non_default_v_level_changes_the_cbr_bitrate(tmp_path):
    source = tmp_path / "tune.wav"
    write_tone(source, "pcm_s16le")
    target = tmp_path / "stage" / "music.mp3"

    convert_to_mp3(source, target, level=9)

    expected_bitrate = mp3_bitrate_for_level(9) * 1000
    _frames, bitrates = mp3_frame_bitrates(target.read_bytes())
    assert bitrates == {expected_bitrate}
    assert "64.mp3" in sample_path_for_level(9).name


def test_invalid_v_level_and_cbr_bitrate_are_rejected(tmp_path):
    source = tmp_path / "tune.wav"
    write_tone(source, "pcm_s16le")
    target = tmp_path / "stage" / "music.mp3"

    with pytest.raises(AudioError, match="V level"):
        mp3_bitrate_for_level(10)
    with pytest.raises(AudioError, match="V level"):
        convert_to_mp3(source, target, level=-1)
    with pytest.raises(AudioError, match="Unsupported MP3 CBR bitrate"):
        encode_cbr_mp3(source, target, 100)
    assert not target.exists()


def test_invalid_audio_raises_and_removes_partial_output(tmp_path):
    source = tmp_path / "broken.ogg"
    source.write_bytes(b"not audio")
    target = tmp_path / "stage" / "music.mp3"

    with pytest.raises(AudioError, match="Could not convert the music file to MP3"):
        convert_to_mp3(source, target)
    assert not target.exists()
