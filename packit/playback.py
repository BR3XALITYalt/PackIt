"""Play MP3 quality samples with the Windows MCI player."""

from __future__ import annotations

import ctypes
import os
from pathlib import Path


class AudioPlaybackError(RuntimeError):
    """An audio sample could not be played."""


class Mp3Player:
    """Small one-track MCI player used for the quality samples."""

    _ALIAS = "packit_sample"

    def __init__(self) -> None:
        self._open = False
        self._mci = None
        if os.name == "nt":
            try:
                mci = ctypes.windll.winmm.mciSendStringW
                mci.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_void_p]
                mci.restype = ctypes.c_uint
                self._mci = mci
            except (AttributeError, OSError):
                self._mci = None

    def _error_text(self, code: int) -> str:
        try:
            buffer = ctypes.create_unicode_buffer(256)
            ctypes.windll.winmm.mciGetErrorStringW(code, buffer, len(buffer))
            if buffer.value:
                return buffer.value
        except (AttributeError, OSError):
            pass
        return f"MCI error {code}"

    def _command(self, command: str) -> str:
        if self._mci is None:
            raise AudioPlaybackError(
                "Sample playback uses the Windows MCI player. Run PackIt on Windows to hear samples."
            )
        buffer = ctypes.create_unicode_buffer(256)
        code = int(self._mci(command, buffer, len(buffer), None))
        if code:
            raise AudioPlaybackError(self._error_text(code))
        return buffer.value

    def play(self, path: Path) -> None:
        if self._mci is None:
            raise AudioPlaybackError(
                "Sample playback uses the Windows MCI player. Run PackIt on Windows to hear samples."
            )
        path = Path(path)
        if not path.is_file():
            raise AudioPlaybackError(f"The quality sample was not found: {path.name}.")
        self.stop()
        try:
            self._command(f'open "{path}" type mpegvideo alias {self._ALIAS}')
            self._open = True
            self._command(f"play {self._ALIAS} from 0")
        except AudioPlaybackError:
            if self._open:
                self.stop()
            raise

    def is_playing(self) -> bool:
        if self._mci is None or not self._open:
            return False
        try:
            return self._command(f"status {self._ALIAS} mode").strip().lower() == "playing"
        except AudioPlaybackError:
            return False

    def stop(self) -> None:
        if self._mci is None or not self._open:
            return
        for command in (f"stop {self._ALIAS}", f"close {self._ALIAS}"):
            try:
                self._command(command)
            except AudioPlaybackError:
                pass
        self._open = False
