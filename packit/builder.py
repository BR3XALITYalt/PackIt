"""Build engine: compress with FreeArc, compile with Inno Setup, clean up."""

from __future__ import annotations

import codecs
import locale
import os
import shutil
import subprocess
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .discovery import ToolSet, find_arc, find_iscc, find_srep, find_unarc
from .freearc import SREP_ARC_INI, build_add_args, build_test_args, clean_log_line, parse_percent
from .images import AssetError, prepare_branding
from .iss import generate_iss
from .models import InstallerConfig


class BuildError(Exception):
    """The build failed with a message that the user can act on."""


class BuildCancelled(BuildError):
    """The user cancelled the build."""


@dataclass
class BuildEvent:
    kind: str                     # stage, progress, log, done
    message: str = ""
    stage: str = ""
    percent: float | None = None
    result: "BuildResult | None" = None


@dataclass
class BuildResult:
    installer_path: Path
    installer_bytes: int
    archive_bytes: int
    source_bytes: int
    file_count: int
    duration_seconds: float

    @property
    def archive_percent(self) -> float:
        return (self.archive_bytes / self.source_bytes * 100.0) if self.source_bytes else 0.0

    @property
    def saved_bytes(self) -> int:
        return max(0, self.source_bytes - self.archive_bytes)


EventCallback = Callable[[BuildEvent], None]


def format_bytes(value: int) -> str:
    size = float(value)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024.0 or unit == "GB":
            if unit == "B":
                return f"{int(size)} B"
            return f"{size:.1f} {unit}"
        size /= 1024.0
    return f"{size:.1f} GB"


def _check_cancel(cancel_event: threading.Event | None) -> None:
    if cancel_event is not None and cancel_event.is_set():
        raise BuildCancelled("Build cancelled.")


def _tail(lines: list[str], count: int = 4) -> str:
    helpful = [line for line in lines if line.strip()][-count:]
    return (" " + " | ".join(helpful)) if helpful else ""


def resolve_tools(config: InstallerConfig) -> ToolSet:
    """Find the bundled FreeArc files and the Inno Setup compiler."""
    arc = find_arc()
    unarc = find_unarc()
    problems: list[str] = []
    if arc is None or unarc is None:
        problems.append(
            "The bundled FreeArc files are missing. Restore the 'vendor/freearc' folder "
            "(Arc.exe, arc.groups, arc.ini and unarc.dll)."
        )

    srep = find_srep()
    if config.compression.uses_srep and srep is None:
        problems.append(
            "The bundled srep64 file is missing. Restore 'vendor/freearc/srep64.exe' "
            "or pick another compression level."
        )

    preferred = config.iscc_path.strip()
    chosen = find_iscc(preferred)
    if chosen is None or not chosen.is_file():
        if preferred and not Path(preferred).expanduser().is_file():
            problems.append(
                f"The selected Inno Setup compiler was not found: {preferred}. "
                "Use 'Locate ISCC.exe' on the Build step."
            )
        else:
            problems.append(
                "Inno Setup was not found. Restore the bundled 'vendor/inno' folder, "
                "install Inno Setup 6 or newer, or use 'Locate ISCC.exe' on the Build step."
            )

    if problems:
        raise BuildError("\n".join(problems))
    assert arc is not None and unarc is not None
    return ToolSet(arc_exe=arc, unarc_dll=unarc, iscc=chosen, srep_exe=srep)


def _scan_game_folder(game_dir: Path) -> tuple[int, int, list[str]]:
    count = 0
    total = 0
    entries: list[str] = []
    try:
        for root, dirs, files in os.walk(game_dir):
            dirs.sort()
            files.sort()
            rel_root = Path(root).relative_to(game_dir)
            for name in dirs:
                rel = (rel_root / name).as_posix().replace("/", "\\")
                entries.append(f"D|{rel}")
            for name in files:
                path = Path(root) / name
                try:
                    total += path.stat().st_size
                except OSError:
                    pass
                count += 1
                rel = (rel_root / name).as_posix().replace("/", "\\")
                entries.append(f"F|{rel}")
    except OSError as exc:
        raise BuildError(f"Could not read the game folder: {exc}") from exc
    entries.sort()
    return count, total, entries


def _run_tool(cmd: list[str], cwd: Path, on_line: Callable[[str], None],
              cancel_event: threading.Event | None = None) -> int:
    """Run a console tool, stream its output, and support cancellation."""
    creationflags = 0
    if os.name == "nt":
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        process = subprocess.Popen(
            cmd,
            cwd=str(cwd),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            creationflags=creationflags,
            env=os.environ.copy(),
        )
    except OSError as exc:
        raise BuildError(f"Could not start {Path(cmd[0]).name}: {exc}") from exc

    cancelled = {"flag": False}

    def watch() -> None:
        while process.poll() is None:
            if cancel_event is not None and cancel_event.is_set():
                cancelled["flag"] = True
                try:
                    process.terminate()
                except OSError:
                    pass
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    try:
                        process.kill()
                    except OSError:
                        pass
                return
            time.sleep(0.08)

    watcher = threading.Thread(target=watch, daemon=True)
    watcher.start()

    encoding = "utf-8"
    if os.name == "nt":
        encoding = locale.getpreferredencoding(False) or "utf-8"
    decoder = codecs.getincrementaldecoder(encoding)(errors="replace")
    buffer = ""
    stream = process.stdout
    assert stream is not None
    try:
        while True:
            chunk = os.read(stream.fileno(), 4096)
            if not chunk:
                break
            buffer += decoder.decode(chunk)
            while True:
                cr = buffer.find("\r")
                lf = buffer.find("\n")
                spots = [spot for spot in (cr, lf) if spot != -1]
                if not spots:
                    break
                index = min(spots)
                line = buffer[:index]
                if buffer[index] == "\r" and index + 1 < len(buffer) and buffer[index + 1] == "\n":
                    buffer = buffer[index + 2:]
                else:
                    buffer = buffer[index + 1:]
                on_line(line)
        buffer += decoder.decode(b"", final=True)
        if buffer:
            on_line(buffer)
    finally:
        try:
            stream.close()
        except OSError:
            pass
        if process.poll() is None and not cancelled["flag"]:
            try:
                process.terminate()
            except OSError:
                pass

    returncode = process.wait()
    watcher.join(timeout=1.0)
    if cancelled["flag"] or (cancel_event is not None and cancel_event.is_set()):
        raise BuildCancelled("Build cancelled.")
    return returncode


def _cleanup_stage(stage_dir: Path, emit: Callable[..., None]) -> None:
    if not stage_dir.exists():
        return
    shutil.rmtree(stage_dir, ignore_errors=True)
    if stage_dir.exists():
        emit("log", f"Warning: could not remove all temporary files in {stage_dir}.")
    else:
        emit("log", "Removed temporary build files.")


def build_installer(
    config: InstallerConfig,
    *,
    on_event: EventCallback | None = None,
    cancel_event: threading.Event | None = None,
    tools: ToolSet | None = None,
    work_root: Path | None = None,
) -> BuildResult:
    """Build the installer and return details about the result.

    The game folder is only read. Everything else happens in a fresh temporary
    folder that is removed on success, failure and cancellation.
    """
    started = time.monotonic()

    def emit(kind: str, message: str = "", stage: str = "", percent: float | None = None,
             result: BuildResult | None = None) -> None:
        if on_event is not None:
            on_event(BuildEvent(kind=kind, message=message, stage=stage, percent=percent, result=result))

    stage_dir: Path | None = None
    try:
        emit("stage", "Checking project...", "check", 0.0)
        errors = config.validate()
        if errors:
            raise BuildError("\n".join(errors))
        if tools is None:
            tools = resolve_tools(config)
        for label, path in (("FreeArc", tools.arc_exe), ("FreeArc unpacker", tools.unarc_dll)):
            if not Path(path).is_file():
                raise BuildError(f"{label} was not found: {path}")
        if tools.iscc is None or not Path(tools.iscc).is_file():
            raise BuildError("Inno Setup compiler (ISCC.exe) was not found.")
        if config.compression.uses_srep:
            if tools.srep_exe is None or not Path(tools.srep_exe).is_file():
                raise BuildError(
                    "Insane compression needs srep64, but it was not found. "
                    "Restore vendor/freearc/srep64.exe or pick another compression level."
                )
        _check_cancel(cancel_event)

        game_dir = Path(config.game_dir).expanduser().resolve()
        output_dir = Path(config.output_dir).expanduser().resolve()
        file_count, source_bytes, manifest_entries = _scan_game_folder(game_dir)
        if file_count == 0:
            raise BuildError("The game folder is empty. Add game files before building.")

        emit("log", f"Game folder: {game_dir}")
        emit("log", f"Files to compress: {file_count} ({format_bytes(source_bytes)})")
        emit("log", f"Compression: {config.compression.title} ({config.compression.flag}, solid)")
        if config.compression.uses_srep:
            emit(
                "log",
                "Warning: Insane compression uses srep64 and LZMA with a 512 MB dictionary. "
                "It can need 6 to 8 GB of RAM, extra temporary disk space and several times "
                "longer than Maximum.",
            )
        emit("log", f"FreeArc: {tools.arc_exe}")
        emit("log", f"Inno Setup compiler: {tools.iscc}")

        stage_dir = Path(tempfile.mkdtemp(prefix="packit-", dir=str(work_root) if work_root else None))
        archive_path = stage_dir / "payload.arc"

        # ----- 1. Compress with FreeArc -----
        emit("stage", "Compressing game files with FreeArc...", "compress", 4.0)
        add_cmd = build_add_args(tools.arc_exe, archive_path, config.compression)
        emit("log", "Running: " + " ".join(f'"{part}"' if " " in part else part for part in add_cmd))
        compress_lines: list[str] = []

        def on_compress_line(raw: str) -> None:
            _check_cancel(cancel_event)
            percent = parse_percent(raw)
            if percent is not None:
                emit("progress", "", "compress", 4.0 + percent * 0.66)
            clean = clean_log_line(raw)
            if clean:
                compress_lines.append(clean)
                emit("log", clean)

        returncode = _run_tool(add_cmd, game_dir, on_compress_line, cancel_event)
        if returncode != 0:
            raise BuildError(
                f"FreeArc could not compress the game (exit code {returncode})."
                + _tail(compress_lines)
            )
        _check_cancel(cancel_event)
        if not archive_path.is_file() or archive_path.stat().st_size == 0:
            raise BuildError("FreeArc finished, but no archive was created.")
        archive_bytes = archive_path.stat().st_size
        emit("progress", "", "compress", 70.0)
        emit(
            "log",
            f"FreeArc archive: {format_bytes(archive_bytes)} "
            f"({archive_bytes / source_bytes * 100.0:.1f}% of the original size).",
        )

        # ----- 2. Optional integrity test -----
        if config.verify_archive:
            emit("stage", "Checking the archive...", "verify", 70.5)
            test_cmd = build_test_args(tools.arc_exe, archive_path)
            emit("log", "Running: " + " ".join(f'"{part}"' if " " in part else part for part in test_cmd))
            test_lines: list[str] = []

            def on_test_line(raw: str) -> None:
                _check_cancel(cancel_event)
                percent = parse_percent(raw)
                if percent is not None:
                    emit("progress", "", "verify", 70.5 + percent * 0.075)
                clean = clean_log_line(raw)
                if clean:
                    test_lines.append(clean)
                    emit("log", clean)

            returncode = _run_tool(test_cmd, game_dir, on_test_line, cancel_event)
            if returncode != 0:
                raise BuildError(
                    f"FreeArc found a problem in the archive (exit code {returncode})."
                    + _tail(test_lines)
                )
            emit("progress", "", "verify", 78.0)

        # ----- 3. Artwork, music and license -----
        emit("stage", "Preparing branding and music...", "assets", 79.0)
        try:
            assets = prepare_branding(config, stage_dir)
        except AssetError as exc:
            raise BuildError(str(exc)) from exc
        shutil.copyfile(tools.unarc_dll, stage_dir / "assets" / "unarc.dll")
        if config.compression.uses_srep:
            assert tools.srep_exe is not None
            try:
                shutil.copyfile(tools.srep_exe, stage_dir / "assets" / "srep64.exe")
                (stage_dir / "assets" / "arc.ini").write_text(
                    SREP_ARC_INI, encoding="utf-8", newline=""
                )
            except OSError as exc:
                raise BuildError(f"Could not stage the srep64 files: {exc}") from exc
            emit("log", "Staged srep64 and arc.ini for installer extraction.")
        manifest_path = stage_dir / "assets" / "packit_manifest.txt"
        try:
            manifest_path.write_text(
                "\r\n".join(manifest_entries) + ("\r\n" if manifest_entries else ""),
                encoding="utf-8-sig",
                newline="",
            )
        except OSError as exc:
            raise BuildError(f"Could not write the uninstall manifest: {exc}") from exc
        emit("log", f"Uninstall manifest: {len(manifest_entries)} entries.")
        emit("log", "Prepared installer artwork, icon and wizard images.")
        if assets.music_rel:
            emit("log", "Background music is ready as MP3.")

        # ----- 4. Write the Inno Setup script -----
        iss_path = stage_dir / "installer.iss"
        iss_text = generate_iss(config, assets)
        try:
            iss_path.write_text(iss_text, encoding="utf-8-sig", newline="")
        except OSError as exc:
            raise BuildError(f"Could not write the Inno Setup script: {exc}") from exc

        # ----- 5. Compile with Inno Setup -----
        emit("stage", "Compiling the installer with Inno Setup...", "compile", 82.0)
        emit("log", "Running Inno Setup compiler...")
        compile_lines: list[str] = []

        def on_compile_line(raw: str) -> None:
            _check_cancel(cancel_event)
            clean = clean_log_line(raw)
            if clean:
                compile_lines.append(clean)
                emit("log", clean)

        returncode = _run_tool([str(tools.iscc), str(iss_path)], stage_dir, on_compile_line, cancel_event)
        if returncode != 0:
            raise BuildError(
                f"Inno Setup could not compile the installer (exit code {returncode})."
                + _tail(compile_lines, 6)
            )
        setup_exe = stage_dir / "output" / "Setup.exe"
        if not setup_exe.is_file():
            raise BuildError("Inno Setup finished, but no installer was created.")
        emit("progress", "", "compile", 97.0)

        # ----- 6. Move the finished installer to the output folder -----
        emit("stage", "Saving the installer...", "finalize", 98.0)
        final_path = output_dir / config.installer_filename
        temp_final = output_dir / f".{config.installer_slug}.{os.getpid()}.tmp"
        try:
            output_dir.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(setup_exe, temp_final)
            os.replace(temp_final, final_path)
        except OSError as exc:
            try:
                if temp_final.exists():
                    temp_final.unlink()
            except OSError:
                pass
            raise BuildError(
                f"Could not save the installer to {final_path}. "
                f"If the file is open, close it and try again. ({exc})"
            ) from exc

        installer_bytes = final_path.stat().st_size
        duration = time.monotonic() - started
        result = BuildResult(
            installer_path=final_path,
            installer_bytes=installer_bytes,
            archive_bytes=archive_bytes,
            source_bytes=source_bytes,
            file_count=file_count,
            duration_seconds=duration,
        )

        _check_cancel(cancel_event)
        emit("stage", "Build complete.", "done", 100.0)
        emit(
            "log",
            f"Installer ready: {final_path} ({format_bytes(installer_bytes)}). "
            f"Finished in {duration:.1f} s.",
        )
        _cleanup_stage(stage_dir, emit)
        stage_dir = None
        emit("done", "Build complete.", "done", 100.0, result)
        return result
    finally:
        if stage_dir is not None:
            try:
                _cleanup_stage(stage_dir, emit)
            except Exception:
                shutil.rmtree(stage_dir, ignore_errors=True)
