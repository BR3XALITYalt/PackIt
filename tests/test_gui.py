import json
import threading
import time
from pathlib import Path

import pytest

tk = pytest.importorskip("tkinter")
from tkinter import font as tkfont

import packit.gui as gui
from packit.builder import BuildCancelled, BuildError, BuildEvent, BuildResult
from packit.models import CompressionLevel, InstallerConfig
from packit.gui import WizardApp
from packit.theme import COLORS
from packit.widgets import M3TextField, text_field_geometry


@pytest.fixture
def app():
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"Tk display is not available: {exc}")
    root.geometry("1180x800+0+0")
    application = WizardApp(root, startup_update_check=False)
    root.update()
    yield application
    try:
        application._destroy_now()
    except tk.TclError:
        pass


@pytest.fixture
def game(tmp_path):
    folder = tmp_path / "Starlight Quest"
    folder.mkdir()
    (folder / "game.exe").write_bytes(b"MZ")
    return folder


def make_config(tmp_path: Path, game: Path, **overrides) -> InstallerConfig:
    music = tmp_path / "tune.wav"
    music.write_bytes(b"RIFFfake")
    values = dict(
        game_dir=str(game),
        game_exe="game.exe",
        game_name="Starlight Quest",
        version="2.3.4",
        publisher="Northwind Games",
        install_folder="Starlight Quest",
        installer_name="Starlight Quest-Setup",
        output_dir=str(tmp_path / "out"),
        compression=CompressionLevel.MAXIMUM,
        brand_color="#3B82F6",
        music_file=str(music),
    )
    values.update(overrides)
    return InstallerConfig(**values)


def pump(root: tk.Tk, rounds: int = 3, delay: float = 0.03) -> None:
    for _ in range(rounds):
        root.update_idletasks()
        root.update()
        time.sleep(delay)


def wait_until(root: tk.Tk, predicate, timeout: float = 5.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        root.update()
        if predicate():
            return True
        time.sleep(0.02)
    return False


def test_starts_on_game_step(app):
    assert app.current == 0
    assert app.heading_lbl.cget("text") == "Game details"
    assert app.step_lbl.cget("text") == "Step 1 of 5"
    assert "Game-Setup.exe" in app.installer_preview_var.get()
    assert app.back_btn.enabled is False
    assert app.next_btn.enabled is True
    assert "Inno Setup" in app.sidebar_iscc_var.get()
    assert "FreeArc 0.666" in app.sidebar_arc_var.get()
    assert app.preview_side is not None
    assert app.rail_items and len(app.rail_items) == 5
    assert app.about_btn.text == "About"
    assert app.about_btn._kind == "text"
    assert app.about_btn.winfo_manager() == "pack"


def test_title_autofill_and_manual_overrides(app):
    app.vars["game_name"].set("Star Quest")
    assert app.vars["install_folder"].get() == "Star Quest"
    assert app.vars["installer_name"].get() == "Star Quest-Setup"
    assert "Star Quest-Setup.exe" in app.installer_preview_var.get()

    app._mark_folder_touched()
    app.vars["game_name"].set("Star Quest 2")
    assert app.vars["install_folder"].get() == "Star Quest"
    assert app.vars["installer_name"].get() == "Star Quest 2-Setup"

    app._mark_installer_touched()
    app.vars["game_name"].set("Star Quest 3")
    assert app.vars["installer_name"].get() == "Star Quest 2-Setup"
    assert "Star Quest 2-Setup.exe" in app.installer_preview_var.get()


def test_color_volume_and_music_summary(app, tmp_path, game):
    app._apply_config(make_config(tmp_path, game, music_volume=40))
    assert app.color_hex_lbl.cget("text") == "#3B82F6"
    assert app.color_swatch.color.lower() == "#3b82f6"

    app.vars["brand_color"].set("#F43F5E")
    assert app.color_hex_lbl.cget("text") == "#F43F5E"
    app.vars["brand_color"].set("oops")
    assert app.color_hex_lbl.cget("text") == "Invalid hex"
    assert app.color_hex_lbl.cget("fg") == COLORS.error

    app._set_color("#14B8A6")
    assert app.vars["brand_color"].get() == "#14B8A6"
    assert app.color_hex_lbl.cget("text") == "#14B8A6"

    assert "tune.wav (will convert to MP3)" in app.music_summary_var.get()
    assert "Loops" in app.music_summary_var.get()
    app.bools["music_loop"].set(False)
    assert "Plays once" in app.music_summary_var.get()
    app._on_volume_scale("75")
    assert app.volume_label_var.get() == "75%"
    assert "volume 75%" in app.music_summary_var.get()

    pump(app.root, rounds=5, delay=0.04)
    assert app._preview_side_photo is not None
    assert app.preview_window_title.cget("text") == "Setup - Starlight Quest"
    assert app.preview_title.cget("text") == "Welcome to Starlight Quest Setup Wizard"
    assert "This will install Starlight Quest 2.3.4 on your computer." in app.preview_body.cget("text")
    assert app.preview_music_row.winfo_manager() == "pack"

    app.vars["welcome_title"].set("Welcome to the Starlight Show")
    app.vars["welcome_text"].set("Line one.\n\nLine two.")
    pump(app.root, rounds=5, delay=0.04)
    assert app.preview_title.cget("text") == "Welcome to the Starlight Show"
    assert app.preview_body.cget("text") == "Line one.\n\nLine two."
    assert app._collect_config().welcome_title == "Welcome to the Starlight Show"
    assert app._collect_config().welcome_text == "Line one.\n\nLine two."
    assert app.welcome_text_field.text.get("1.0", "end-1c") == "Line one.\n\nLine two."
    app.welcome_text_field.text.delete("1.0", "end")
    app.welcome_text_field.text.insert("1.0", "Typed message")
    app.welcome_text_field.text.edit_modified(True)
    pump(app.root, rounds=5, delay=0.04)
    assert app.vars["welcome_text"].get() == "Typed message"
    assert "Typed message" in app.preview_body.cget("text")

    mp3 = tmp_path / "tune.mp3"
    mp3.write_bytes(b"ID3fake")
    app.vars["music_file"].set(str(mp3))
    assert "tune.mp3 (will convert to MP3)" in app.music_summary_var.get()
    assert "copied unchanged" not in app.music_summary_var.get()
    assert "160 kbps CBR" in app.music_summary_var.get()

    app.vars["music_file"].set("")
    app._refresh_preview()
    assert app.preview_music_row.winfo_manager() == ""


def test_music_level_defaults_to_v4_and_plays_selected_sample(app, tmp_path, game, monkeypatch):
    samples = {level: tmp_path / f"sample-{level}.mp3" for level in range(10)}
    for sample in samples.values():
        sample.write_bytes(b"ID3fake")
    monkeypatch.setattr(gui, "sample_path_for_level", lambda level: samples[level])
    played: list[Path] = []
    stopped: list[bool] = []
    monkeypatch.setattr(app._sample_player, "play", lambda path: played.append(Path(path)))
    monkeypatch.setattr(app._sample_player, "stop", lambda: stopped.append(True))
    monkeypatch.setattr(app._sample_player, "is_playing", lambda: True)

    app._apply_config(make_config(tmp_path, game))
    stopped.clear()

    assert app._collect_config().music_v_level == 4
    assert app.music_level_var.get() == gui._music_level_label(4)
    assert tuple(app.music_level_combo.cget("values")) == (
        "320 kbps", "256 kbps", "224 kbps", "192 kbps", "160 kbps",
        "128 kbps", "112 kbps", "96 kbps", "80 kbps", "64 kbps",
    )
    assert app.music_level_var.get() == "160 kbps"
    assert "160 kbps CBR" in app.music_summary_var.get()
    assert app.play_sample_btn.text == "Play sample"

    app.play_sample_btn.invoke()
    assert played == [samples[4]]
    assert app.play_sample_btn.text == "Stop"
    app.play_sample_btn.invoke()
    assert app.play_sample_btn.text == "Play sample"
    assert played == [samples[4]]
    assert stopped

    app.music_level_var.set(gui._music_level_label(0))
    assert app._collect_config().music_v_level == 0
    assert "320 kbps CBR" in app.music_summary_var.get()
    app.play_sample_btn.invoke()
    assert played[-1] == samples[0]
    app.music_level_var.set(gui._music_level_label(9))
    assert app.play_sample_btn.text == "Play sample"
    assert app._collect_config().music_v_level == 9


def test_play_sample_warns_when_sample_is_missing(app, tmp_path, monkeypatch):
    warnings: list[str] = []
    monkeypatch.setattr(gui.messagebox, "showwarning", lambda title, message, **kw: warnings.append(message))
    monkeypatch.setattr(gui, "sample_path_for_level", lambda level: tmp_path / "missing.mp3")
    app.play_sample_btn.invoke()
    assert warnings and "not in the samples folder" in warnings[0]
    assert app.play_sample_btn.text == "Play sample"


def test_artwork_page_scrolls_when_it_is_taller_than_the_window(app):
    app._show_step(2)
    pump(app.root, rounds=4)
    assert app.content.inner.winfo_reqheight() > app.content.canvas.winfo_height()
    assert app.content._scrollbar_visible is True
    assert app.content.scrollbar.winfo_manager() == "pack"
    app.content.canvas.yview_moveto(1.0)
    app.root.update()
    assert app.content.canvas.yview()[1] > 0.99


def test_navigation_validates_current_step(app, tmp_path, game, monkeypatch):
    warnings = []
    monkeypatch.setattr(gui.messagebox, "showwarning", lambda title, message, **kw: warnings.append((title, message)))
    app._apply_config(make_config(tmp_path, game))
    app._show_step(0)
    app._next()
    assert app.current == 1
    app._next()
    assert app.current == 2

    app.vars["brand_color"].set("not-a-color")
    app._next()
    assert app.current == 2
    assert warnings and "Brand color" in warnings[-1][1]

    app.vars["brand_color"].set("#3B82F6")
    app._next()
    assert app.current == 3
    app._next()
    assert app.current == 4
    assert app.next_btn.text == "Build installer"
    app._back()
    assert app.current == 3
    app._on_step_click(0)
    assert app.current == 0
    app._on_step_click(4)
    assert app.current == 4


def test_navigation_jumps_to_first_invalid_step(app, tmp_path, game, monkeypatch):
    warnings = []
    monkeypatch.setattr(gui.messagebox, "showwarning", lambda title, message, **kw: warnings.append(message))
    app._apply_config(make_config(tmp_path, game, game_exe="missing.exe"))
    app._show_step(0)
    app._on_step_click(4)
    assert app.current == 0
    assert warnings and "game executable was not found" in warnings[-1]


def test_save_and_open_project(app, tmp_path, game, monkeypatch):
    project = tmp_path / "quest.packit.json"
    monkeypatch.setattr(gui.filedialog, "asksaveasfilename", lambda **kw: str(project))
    app._apply_config(make_config(tmp_path, game, publisher="Northwind Games"))
    app._on_save_project()

    assert project.is_file()
    data = json.loads(project.read_text(encoding="utf-8"))
    assert data["packit_project"] == 1
    assert data["settings"]["game_name"] == "Starlight Quest"
    assert data["settings"]["publisher"] == "Northwind Games"
    assert app.project_path == project
    assert project.name in app.root.title()

    app.vars["game_name"].set("Changed")
    app.vars["publisher"].set("Changed Publisher")
    app._show_step(3)
    monkeypatch.setattr(gui.filedialog, "askopenfilename", lambda **kw: str(project))
    app._on_open_project()

    assert app.current == 0
    assert app.vars["game_name"].get() == "Starlight Quest"
    assert app.vars["publisher"].get() == "Northwind Games"
    assert app.vars["install_folder"].get() == "Starlight Quest"
    assert app.project_path == project


def test_open_invalid_project_shows_error(app, tmp_path, monkeypatch):
    bad = tmp_path / "bad.packit.json"
    bad.write_text("[1, 2, 3]", encoding="utf-8")
    errors = []
    monkeypatch.setattr(gui.messagebox, "showerror", lambda title, message, **kw: errors.append(message))
    monkeypatch.setattr(gui.filedialog, "askopenfilename", lambda **kw: str(bad))
    app._on_open_project()
    assert errors and "could not be read" in errors[0]
    assert app.project_path is None


def test_locate_iscc(app, tmp_path, monkeypatch):
    compiler = tmp_path / "ISCC.exe"
    compiler.write_bytes(b"MZ")
    monkeypatch.setattr(gui.filedialog, "askopenfilename", lambda **kw: str(compiler))
    app._on_locate_iscc()
    assert app.vars["iscc_path"].get() == str(compiler)
    assert app.iscc_status_var.get().startswith("Ready")
    assert "Inno Setup ready" == app.sidebar_iscc_var.get() or "Ready" in app.iscc_status_var.get()


def test_bundled_iscc_status_and_newer_copy(app, tmp_path, monkeypatch):
    bundled = tmp_path / "vendor" / "inno" / "ISCC.exe"
    bundled.parent.mkdir(parents=True)
    bundled.write_bytes(b"MZ")
    monkeypatch.setattr(gui, "find_bundled_iscc", lambda: bundled)
    monkeypatch.setattr(gui, "find_iscc", lambda preferred="": bundled)
    app.vars["iscc_path"].set("")
    app._refresh_tools_status()
    assert "Bundled Inno Setup" in app.iscc_status_var.get()
    assert app.sidebar_iscc_var.get() == "Inno Setup bundled"
    assert app.locate_btn is not None

    newer = tmp_path / "newer" / "ISCC.exe"
    newer.parent.mkdir()
    newer.write_bytes(b"MZ")
    monkeypatch.setattr(gui, "find_iscc", lambda preferred="": Path(preferred) if preferred else bundled)
    app.vars["iscc_path"].set(str(newer))
    app._refresh_tools_status()
    assert app.iscc_status_var.get().startswith("Ready")
    assert app.sidebar_iscc_var.get() == "Inno Setup ready"


def test_build_success_updates_ui(app, tmp_path, game, monkeypatch):
    result_path = tmp_path / "out" / "Starlight Quest-Setup.exe"
    result = BuildResult(
        installer_path=result_path, installer_bytes=2_400_000, archive_bytes=650, source_bytes=1000,
        file_count=2, duration_seconds=1.25,
    )
    calls = []

    def fake_build(config, *, on_event=None, cancel_event=None):
        calls.append(config)
        assert cancel_event is not None
        on_event(BuildEvent("stage", "Compressing game files with FreeArc...", "compress", 10.0))
        on_event(BuildEvent("progress", "", "compress", 55.0))
        on_event(BuildEvent("log", "Fake log line"))
        on_event(BuildEvent("stage", "Build complete.", "done", 100.0))
        on_event(BuildEvent("done", "Build complete.", "done", 100.0, result))
        return result

    monkeypatch.setattr(gui, "build_installer", fake_build)
    app._apply_config(make_config(tmp_path, game))
    app._show_step(4)
    assert app.next_btn.text == "Build installer"
    app._start_build()
    assert app.building
    assert wait_until(app.root, lambda: not app.building)
    pump(app.root, rounds=3)

    assert calls and calls[0].game_name == "Starlight Quest"
    assert app.build_state == "done"
    assert app.build_result is result
    assert app.stage_var.get() == "Build complete."
    assert app.percent_var.get() == "100%"
    assert app.progress.value == 100.0
    assert app.next_btn.text == "Build again"
    assert app.next_btn.enabled is True
    assert app.back_btn.enabled is True
    assert app.result_frame.cget("bg") == COLORS.primary_container
    assert app.result_frame.winfo_manager() == "pack"
    assert app.result_mark.state == "ok"
    assert "Installer ready" in app.result_msg_lbl.cget("text")
    assert "Starlight Quest-Setup.exe" in app.result_msg_lbl.cget("text")
    assert app.open_folder_btn.winfo_manager() == "pack"
    log = app.log_text.get("1.0", "end")
    assert "Fake log line" in log
    assert app.cancel_btn.winfo_manager() == ""


def test_build_failure_shows_error(app, tmp_path, game, monkeypatch):
    def fake_build(config, *, on_event=None, cancel_event=None):
        on_event(BuildEvent("stage", "Compressing game files with FreeArc...", "compress", 10.0))
        raise BuildError("FreeArc could not compress the game (exit code 3).\nDisk full")

    monkeypatch.setattr(gui, "build_installer", fake_build)
    app._apply_config(make_config(tmp_path, game))
    app._show_step(4)
    app._start_build()
    assert wait_until(app.root, lambda: not app.building)
    pump(app.root, rounds=3)

    assert app.build_state == "error"
    assert app.stage_var.get() == "Build failed."
    assert app.next_btn.text == "Build installer"
    assert app.next_btn.enabled is True
    assert "FreeArc could not compress the game" in app.result_msg_lbl.cget("text")
    assert app.result_frame.cget("bg") == COLORS.error_container
    assert app.result_frame.winfo_manager() == "pack"
    assert app.result_mark.state == "error"
    assert app.open_folder_btn.winfo_manager() == ""
    log = app.log_text.get("1.0", "end")
    assert "Disk full" in log


def test_cancel_build_updates_ui(app, tmp_path, game, monkeypatch):
    def fake_build(config, *, on_event=None, cancel_event=None):
        on_event(BuildEvent("stage", "Compressing game files with FreeArc...", "compress", 10.0))
        on_event(BuildEvent("stage", "Checking the archive...", "verify", 70.0))
        while not cancel_event.is_set():
            time.sleep(0.01)
        raise BuildCancelled("Build cancelled.")

    monkeypatch.setattr(gui, "build_installer", fake_build)
    app._apply_config(make_config(tmp_path, game))
    app._show_step(4)
    app._start_build()
    assert wait_until(app.root, lambda: app.stage_var.get() == "Checking the archive...")
    assert app.cancel_btn.enabled is True
    app._cancel_build()
    assert wait_until(app.root, lambda: not app.building)
    pump(app.root, rounds=3)

    assert app.build_state == "cancelled"
    assert app.stage_var.get().startswith("Build cancelled")
    assert "Build cancelled" in app.result_msg_lbl.cget("text")
    assert app.result_frame.cget("bg") == COLORS.error_container
    assert app.open_folder_btn.winfo_manager() == ""
    assert app.next_btn.text == "Build installer"
    assert app.next_btn.enabled is True
    assert app.back_btn.enabled is True
    log = app.log_text.get("1.0", "end")
    assert "Cancelling build..." in log
    assert "Build cancelled." in log


def test_validation_blocks_build(app, tmp_path, game, monkeypatch):
    warnings = []
    called = []
    monkeypatch.setattr(gui.messagebox, "showwarning", lambda title, message, **kw: warnings.append(message))
    monkeypatch.setattr(gui, "build_installer", lambda *a, **kw: called.append(True))
    app._apply_config(make_config(tmp_path, game, game_name="", installer_name=""))
    app._show_step(4)
    app._start_build()
    pump(app.root, rounds=2)

    assert not app.building
    assert not called
    assert warnings and "Enter a game title." in warnings[-1]
    assert app.stage_var.get() == "Ready to build."


def test_validate_step_rejects_unreadable_image(app, tmp_path, game, monkeypatch):
    warnings = []
    monkeypatch.setattr(gui.messagebox, "showwarning", lambda title, message, **kw: warnings.append(message))
    broken = tmp_path / "broken.png"
    broken.write_text("not an image", encoding="utf-8")
    app._apply_config(make_config(tmp_path, game, wizard_image=str(broken)))
    app._show_step(2)
    app._next()
    assert app.current == 2
    assert warnings and "Could not read image" in warnings[-1]


def test_custom_controls_respond_to_keyboard(app, tmp_path, game):
    app._apply_config(make_config(tmp_path, game))
    app._show_step(0)
    app.root.update()

    def press(widget, key: str) -> None:
        widget.focus_force()
        app.root.update()
        widget.event_generate(key)
        app.root.update()

    # Filled button: Return on Next moves to the next step.
    press(app.next_btn, "<Return>")
    assert app.current == 1

    # Radio row: Return selects that row.
    fast_row = app.level_cards[CompressionLevel.FAST.value]
    press(fast_row, "<Return>")
    assert app.vars["compression"].get() == CompressionLevel.FAST.value
    assert fast_row._selected is True

    # Checkbox: Space toggles the real setting.
    before = bool(app.bools["verify_archive"].get())
    press(app.verify_check.box, "<space>")
    assert bool(app.bools["verify_archive"].get()) is (not before)

    app._show_step(2)
    app.root.update()

    # Switch: Space toggles the real setting and refreshes the music summary.
    before_loop = bool(app.bools["music_loop"].get())
    press(app.loop_switch.track, "<space>")
    assert bool(app.bools["music_loop"].get()) is (not before_loop)
    assert ("Plays once" in app.music_summary_var.get()) is before_loop

    # Color preset: Return applies the preset and updates the hex label.
    press(app.preset_swatches["Rose"]["swatch"], "<Return>")
    assert app.vars["brand_color"].get() == "#F43F5E"
    assert app.color_hex_lbl.cget("text") == "#F43F5E"


def test_use_game_exe_icon_for_icon_and_logo(app, tmp_path, game):
    from test_images import make_exe_with_icons, _png_bytes

    exe = make_exe_with_icons(game / "game.exe", [(32, 32, _png_bytes(32, (30, 160, 200, 255)))])
    app.vars["game_dir"].set(str(game))
    app.vars["game_exe"].set("game.exe")

    app._use_game_exe_icon("icon_file")
    app._use_game_exe_icon("small_image")
    app.root.update()

    assert app.vars["icon_file"].get() == str(exe)
    assert app.vars["small_image"].get() == str(exe)
    app._show_step(2)
    app._refresh_preview()
    app.root.update()
    assert app.preview_side.cget("text") == ""


def test_insane_warning_shows_only_for_insane_level(app):
    app._show_step(1)
    app.root.update()
    assert app.insane_warning.winfo_manager() == ""

    app._select_level(CompressionLevel.INSANE.value)
    app.root.update()
    assert app.insane_warning.winfo_manager() == "pack"
    assert "6 to 8 GB of RAM" in app.insane_warning.cget("text")
    assert "srep64" in app.insane_warning.cget("text")
    assert app.level_cards[CompressionLevel.INSANE.value]._selected is True

    app._select_level(CompressionLevel.BALANCED.value)
    app.root.update()
    assert app.insane_warning.winfo_manager() == ""


def test_focus_sets_visible_ring_state(app):
    app.next_btn.focus_force()
    app.root.update()
    if app.next_btn._focused:
        assert app.next_btn.cget("cursor") == "hand2"
    app._show_step(1)
    row = app.level_cards[CompressionLevel.BALANCED.value]
    row.focus_force()
    app.root.update()
    if row.focus_get() == row:
        assert str(row.cget("highlightcolor")) == COLORS.primary


def test_text_field_geometry_follows_scaled_font_metrics(app):
    def walk(widget):
        yield widget
        for child in widget.winfo_children():
            yield from walk(child)

    fields = [w for w in walk(app.pages[0]) if isinstance(w, M3TextField)]
    assert len(fields) == 8
    default_height = fields[0]._height
    old_scaling = float(app.root.tk.call("tk", "scaling"))
    try:
        app.root.tk.call("tk", "scaling", old_scaling * 1.5)
        app.root.update_idletasks()
        field = M3TextField(
            app.pages[0], "Scaled field", tk.StringVar(), helper="Helper text for higher display scaling.",
            font=app._font("body_large"), label_font=app._font("label_small"),
            helper_font=app._font("body_small"),
        )
        field.pack(fill="x")
        app.root.update()

        entry_ls = tkfont.Font(root=app.root, font=app._font("body_large")).metrics("linespace")
        label_ls = tkfont.Font(root=app.root, font=app._font("label_small")).metrics("linespace")
        helper_ls = tkfont.Font(root=app.root, font=app._font("body_small")).metrics("linespace")
        expected = text_field_geometry(entry_ls, label_ls, helper_ls)

        assert field._height == expected["height"] > default_height
        assert field._entry_h == expected["entry_h"] >= entry_ls
        assert field._entry_y >= field._label_y + label_ls
        assert field._height >= field._entry_y + field._entry_h + 2
        assert field._helper_gap == expected["helper_gap"]
        assert float(field.canvas.cget("height")) == field._height
        assert tuple(map(float, field.canvas.coords(field._label_item))) == (field._label_x, field._label_y)
        assert tuple(map(float, field.canvas.coords(field._window)[:2])) == (field._pad_x, field._entry_y)
        assert int(float(field.canvas.itemcget(field._window, "height"))) == field._entry_h
        assert abs(int(field.helper_lbl.cget("wraplength")) - max(80, field.winfo_width() - field._label_x - 1)) <= 2
        field.destroy()
    finally:
        app.root.tk.call("tk", "scaling", old_scaling)
        app.root.update_idletasks()


def test_about_dialog_shows_info_and_update(app, monkeypatch):
    current = gui.__version__
    info = gui.UpdateInfo(
        current_version=current, latest_version="9.9.9",
        release_url="https://example.test/releases/v9.9.9", update_available=True,
    )
    calls = []
    monkeypatch.setattr(gui, "check_for_update", lambda version: calls.append(version) or info)
    opened = []
    monkeypatch.setattr(gui.webbrowser, "open", lambda url: opened.append(url) or True)

    app.about_btn.invoke()
    assert app.about_window is not None
    app.root.update()
    assert app.about_window.cget("bg") == COLORS.surface_container_high
    assert app.about_title_lbl.cget("text") == "PackIt!"
    assert app.about_version_lbl.cget("text") == f"Version {current}"
    assert app.about_close_btn._kind == "text"
    assert wait_until(app.root, lambda: "9.9.9 is available" in app.update_status_var.get())
    pump(app.root, rounds=3)

    assert calls == [current]
    assert app.update_result is info
    assert app.update_check_btn.text == "Check again"
    assert app.update_check_btn.enabled is True
    assert app.update_open_btn.winfo_manager() == "pack"
    app._open_update_page()
    assert opened == ["https://example.test/releases/v9.9.9"]

    app._close_about()
    assert app.about_window is None


def test_about_dialog_cycles_focus_between_actions(app, monkeypatch):
    monkeypatch.setattr(
        gui, "check_for_update",
        lambda version: gui.UpdateInfo(version, version, "https://example.test", False),
    )
    app._open_about()
    assert wait_until(app.root, lambda: "latest version" in app.update_status_var.get())
    pump(app.root, rounds=3)

    app.about_close_btn.focus_force()
    app.root.update()
    app._cycle_about_focus(False)
    app.root.update()
    assert app.about_window.focus_get() is app.update_check_btn
    app._cycle_about_focus(True)
    app.root.update()
    assert app.about_window.focus_get() is app.about_close_btn
    app._close_about()


def test_about_dialog_shows_update_error(app, monkeypatch):
    def fail(version):
        raise gui.UpdateCheckError("Offline test.")

    monkeypatch.setattr(gui, "check_for_update", fail)
    app._open_about()
    assert wait_until(app.root, lambda: "Could not check for updates. Offline test." == app.update_status_var.get())
    pump(app.root, rounds=3)

    assert app.update_result is None
    assert app.update_check_btn.text == "Check again"
    assert app.update_check_btn.enabled is True
    assert app.update_open_btn.winfo_manager() == ""
    app._close_about()


def test_startup_update_check_shows_notice(monkeypatch):
    current = gui.__version__
    info = gui.UpdateInfo(
        current_version=current, latest_version="9.9.9",
        release_url="https://example.test/releases/v9.9.9", update_available=True,
    )
    calls = []
    monkeypatch.setattr(gui, "check_for_update", lambda version: calls.append(version) or info)
    opened = []
    monkeypatch.setattr(gui.webbrowser, "open", lambda url: opened.append(url) or True)
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"Tk display is not available: {exc}")
    root.geometry("1180x800+0+0")
    application = WizardApp(root)
    try:
        root.update()
        assert wait_until(root, lambda: application.update_notice.winfo_manager() == "pack")
        assert calls == [current]
        assert application.update_notice_var.get() == (
            f"PackIt 9.9.9 is available. You have {current}."
        )
        assert application.update_notice_lbl.cget("bg") == COLORS.primary_container
        assert application.update_notice_open_btn.winfo_manager() == "pack"

        application.update_notice_open_btn.invoke()
        assert opened == ["https://example.test/releases/v9.9.9"]
        application.update_notice_dismiss_btn.invoke()
        root.update()
        assert application.update_notice.winfo_manager() == ""
        assert application.startup_update_result is None
    finally:
        application._destroy_now()


def test_startup_update_check_stays_quiet(app, monkeypatch):
    current = gui.__version__
    monkeypatch.setattr(
        gui, "check_for_update",
        lambda version: gui.UpdateInfo(version, version, "https://example.test", False),
    )
    app._start_startup_update_check()
    assert wait_until(app.root, lambda: app._startup_update_queue is None)
    assert app.update_notice.winfo_manager() == ""

    def fail(version):
        raise gui.UpdateCheckError("Offline test.")

    monkeypatch.setattr(gui, "check_for_update", fail)
    app._start_startup_update_check()
    assert wait_until(app.root, lambda: app._startup_update_queue is None)
    assert app.update_notice.winfo_manager() == ""


def test_save_build_log_button_writes_log(app, tmp_path, monkeypatch):
    target = tmp_path / "build.log"
    asked = []

    def fake_save(**kwargs):
        asked.append(kwargs)
        return str(target)

    monkeypatch.setattr(gui.filedialog, "asksaveasfilename", fake_save)
    app._show_step(4)
    app._append_log("Line one")
    app._append_log("Line two", "err")
    assert app.save_log_btn.winfo_manager() == "pack"
    app.save_log_btn.invoke()

    assert target.is_file()
    text = target.read_text(encoding="utf-8")
    assert "Line one" in text
    assert "Line two" in text
    assert asked and asked[0]["initialfile"] == "packit-build.log"
    assert "Build log saved:" in app.log_text.get("1.0", "end")


def test_save_build_log_cancel_does_nothing(app, monkeypatch):
    monkeypatch.setattr(gui.filedialog, "asksaveasfilename", lambda **kw: "")
    before = app.log_text.get("1.0", "end-1c")
    app.save_log_btn.invoke()
    assert app.log_text.get("1.0", "end-1c") == before


def test_rail_and_preview_fit_at_high_scaling():
    base_scaling = 96.0 / 72.0
    for factor in (1.5, 2.0):
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            pytest.skip(f"Tk display is not available: {exc}")
        old_scaling = float(root.tk.call("tk", "scaling"))
        application = None
        try:
            root.tk.call("tk", "scaling", base_scaling * factor)
            root.geometry("1180x800+0+0")
            application = WizardApp(root, startup_update_check=False)
            pump(root, rounds=6, delay=0.04)

            for item in application.rail_items:
                canvas = item["canvas"]
                bbox = canvas.bbox("all")
                assert bbox is not None
                assert bbox[0] >= 0 and bbox[1] >= 0
                assert bbox[2] <= canvas.winfo_width() + 1
                assert bbox[3] <= canvas.winfo_height() + 1

            application._show_step(2)
            pump(root, rounds=6, delay=0.04)
            page = application.pages[2]
            assert page.winfo_reqwidth() <= application.content.canvas.winfo_width() + 4
            preview = application.preview_window_title.master.master
            assert preview.winfo_rootx() + preview.winfo_width() <= page.winfo_rootx() + page.winfo_width() + 1
            assert application.preview_title.winfo_width() >= application.preview_title.winfo_reqwidth()
            assert application.preview_body.winfo_width() >= application.preview_body.winfo_reqwidth()

            if factor >= 2.0:
                assert application.rail.winfo_width() > 132
                assert application._rail_scrollbar_visible is True
                assert application.rail_inner.winfo_reqheight() > application.rail_canvas.winfo_height()
                assert application._branding_stacked is True
                application.rail_canvas.yview_moveto(1.0)
                root.update()
                assert application.rail_canvas.yview()[1] > 0.99

            application._show_step(0)
            pump(root, rounds=4, delay=0.03)
            assert application.pages[0].winfo_reqwidth() <= application.content.canvas.winfo_width() + 4
        finally:
            if application is not None:
                try:
                    application._destroy_now()
                except tk.TclError:
                    pass
            try:
                root.tk.call("tk", "scaling", old_scaling)
                root.destroy()
            except tk.TclError:
                pass


def test_ui_copy_avoids_slop_patterns():
    source = Path(gui.__file__).read_text(encoding="utf-8")
    for token in ("\u2014", "\u2192", "\u2197", "\u00b7", "RECOMMENDED", "STEP "):
        assert token not in source, f"slop token found in gui.py: {token!r}"
    assert gui.STEP_NAMES == ["Game", "Compression", "Artwork", "Shortcuts", "Build"]
    for heading, subheading in gui.STEP_HEADINGS:
        assert heading == heading.strip() and not heading.isupper()
        assert subheading and not subheading.isupper()
