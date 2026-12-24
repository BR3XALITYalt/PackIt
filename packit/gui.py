"""Tkinter wizard for PackIt: compress a game, brand it, build an installer.

The interface uses a light Material Design 3 theme with semantic color and
type tokens from packit.theme. Navigation is a compact navigation rail, each
step lives directly on the surface, and controls are custom M3 canvases.
"""

from __future__ import annotations

import json
import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import colorchooser, filedialog, font as tkfont, messagebox, ttk
from typing import Callable

from PIL import Image, ImageTk

from . import APP_NAME, __version__
from .audio import (
    DEFAULT_MP3_LEVEL,
    MP3_BITRATES_BY_LEVEL,
    MP3_LEVEL_COUNT,
    mp3_bitrate_for_level,
    sample_path_for_level,
)
from .builder import BuildCancelled, BuildError, BuildEvent, BuildResult, build_installer, format_bytes
from .discovery import find_bundled_iscc, find_bundled_tools, find_iscc
from .icons import draw_step_icon
from .images import AssetError, check_image_file, load_preview, make_default_icon
from .playback import AudioPlaybackError, Mp3Player
from .models import (
    DEFAULT_ACCENT,
    HEX_COLOR_RE,
    PRESET_COLORS,
    CompressionLevel,
    InstallerConfig,
    sanitize_file_name,
)
from .theme import COLORS, SPACE, TYPE_SCALE, blend
from .updates import UpdateCheckError, UpdateInfo, check_for_update
from .widgets import (
    M3Button,
    M3Check,
    M3ProgressBar,
    M3RadioRow,
    M3Switch,
    M3Swatch,
    M3TextArea,
    M3TextField,
    ScrollableFrame,
    StatusMark,
    parent_bg,
    round_rect,
)

STEP_NAMES = ["Game", "Compression", "Artwork", "Shortcuts", "Build"]
STEP_KEYS = ["game", "compression", "artwork", "shortcuts", "build"]
STEP_HEADINGS = [
    ("Game details", "Choose the folder to compress and the details players see during setup."),
    ("Compression", "Pick how hard FreeArc works. Every level builds one solid archive."),
    ("Branding and music", "Add artwork, a brand color, a license page and optional background music."),
    ("Shortcuts", "Choose what setup adds after it extracts the game."),
    ("Build installer", "Review the summary, then compress with FreeArc and compile with Inno Setup."),
]
RAIL_WIDTH = 132


def _derive_folder_name(title: str) -> str:
    return sanitize_file_name(title, "")


def _music_level_label(level: int) -> str:
    return f"{mp3_bitrate_for_level(level)} kbps"


def _rail_round_points(x1: float, y1: float, x2: float, y2: float, radius: float) -> list[float]:
    radius = max(0.0, min(radius, (x2 - x1) / 2, (y2 - y1) / 2))
    if radius <= 0:
        return [x1, y1, x2, y1, x2, y2, x1, y2]
    return [
        x1 + radius, y1, x2 - radius, y1, x2, y1, x2, y1 + radius,
        x2, y2 - radius, x2, y2, x2 - radius, y2, x1 + radius, y2,
        x1, y2, x1, y2 - radius, x1, y1 + radius, x1, y1,
    ]


class WizardApp:
    """The whole GUI. One instance lives for one root window."""

    def __init__(self, root: tk.Tk, *, startup_update_check: bool = True) -> None:
        self.root = root
        self.current = 0
        self.project_path: Path | None = None
        self.building = False
        self.closing = False
        self.destroyed = False
        self.cancel_event: threading.Event | None = None
        self.queue: queue.Queue[BuildEvent] = queue.Queue()
        self.build_result: BuildResult | None = None
        self.build_state = "idle"
        self._loading = False
        self._folder_touched = False
        self._installer_touched = False
        self._preview_after_id: str | None = None
        self._poll_id: str | None = None
        self._preview_side_photo: ImageTk.PhotoImage | None = None
        self._window_icon_photo: ImageTk.PhotoImage | None = None
        self._rail_logo_photo: ImageTk.PhotoImage | None = None
        self._rail_photos: list[ImageTk.PhotoImage] = []
        self.rail_items: list[dict[str, object]] = []
        self.about_window: tk.Toplevel | None = None
        self._about_poll_id: str | None = None
        self._about_update_queue: queue.Queue[tuple[str, object]] | None = None
        self._about_icon_photo: ImageTk.PhotoImage | None = None
        self.update_result: UpdateInfo | None = None
        self._startup_poll_id: str | None = None
        self._startup_update_queue: queue.Queue[tuple[str, object]] | None = None
        self.startup_update_result: UpdateInfo | None = None
        self._sample_player = Mp3Player()
        self._playing_sample: Path | None = None
        self._sample_poll_id: str | None = None

        self._setup_fonts()
        self._setup_window()
        self._create_vars()
        self._build_layout()
        self._bind_traces()
        self._apply_config(InstallerConfig(output_dir=str(Path.home() / "PackIt Output")))
        self._show_step(0)

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.bind("<Control-s>", lambda _e: self._on_save_project())
        self.root.bind("<Control-o>", lambda _e: self._on_open_project())
        self._poll_id = self.root.after(60, self._poll_build_queue)
        if startup_update_check:
            self._start_startup_update_check()

    # ------------------------------------------------------------------ setup

    def _setup_fonts(self) -> None:
        families = set(tkfont.families(self.root))
        self.family = next(
            (
                name for name in (
                    "Segoe UI Variable Text", "Segoe UI", "SF Pro Text", "Ubuntu",
                    "Noto Sans", "DejaVu Sans", "Liberation Sans", "Helvetica", "Arial",
                ) if name in families
            ),
            tkfont.nametofont("TkDefaultFont").actual("family"),
        )
        self.mono_family = next(
            (
                name for name in (
                    "Cascadia Mono", "Consolas", "Source Code Pro", "DejaVu Sans Mono",
                    "Liberation Mono", "Courier New",
                ) if name in families
            ),
            tkfont.nametofont("TkFixedFont").actual("family"),
        )

    def _font(self, role: str) -> tuple[str, int, str]:
        size, weight = TYPE_SCALE[role]
        return (self.family, size, weight)

    def _setup_window(self) -> None:
        root = self.root
        root.title(f"{APP_NAME} - Installer Maker")
        root.configure(bg=COLORS.surface)
        root.geometry("1180x800")
        root.minsize(1040, 740)

        primary_rgb = tuple(int(COLORS.primary[i:i + 2], 16) for i in (1, 3, 5))
        try:
            icon = make_default_icon(primary_rgb).resize((64, 64), Image.LANCZOS)
            self._window_icon_photo = ImageTk.PhotoImage(icon)
            root.iconphoto(True, self._window_icon_photo)
        except Exception:
            pass

        style = ttk.Style(root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure(
            "M3.Horizontal.TScale",
            troughcolor=COLORS.surface_container_highest,
            background=COLORS.primary,
            bordercolor=COLORS.surface_container_highest,
            lightcolor=COLORS.primary,
            darkcolor=COLORS.primary,
            sliderrelief="flat",
            sliderlength=18,
            gripcount=0,
        )
        style.map(
            "M3.Horizontal.TScale",
            background=[("active", blend(COLORS.primary, COLORS.on_primary, 0.08))],
            troughcolor=[("active", COLORS.surface_container_highest)],
        )
        style.configure(
            "M3.TCombobox",
            fieldbackground=COLORS.surface_container_highest,
            background=COLORS.surface_container_highest,
            foreground=COLORS.on_surface,
            arrowcolor=COLORS.on_surface_variant,
            bordercolor=COLORS.outline,
            lightcolor=COLORS.surface_container_highest,
            darkcolor=COLORS.surface_container_highest,
            padding=6,
        )
        style.map(
            "M3.TCombobox",
            fieldbackground=[("readonly", COLORS.surface_container_highest)],
            foreground=[("readonly", COLORS.on_surface)],
            selectbackground=[("readonly", COLORS.primary)],
            selectforeground=[("readonly", COLORS.on_primary)],
            bordercolor=[("focus", COLORS.primary)],
            arrowcolor=[("active", COLORS.primary)],
        )
        style.configure(
            "M3.Vertical.TScrollbar",
            troughcolor=COLORS.surface,
            background=COLORS.outline_variant,
            bordercolor=COLORS.surface,
            lightcolor=COLORS.outline_variant,
            darkcolor=COLORS.outline_variant,
            arrowcolor=COLORS.on_surface_variant,
            gripcount=0,
            arrowsize=11,
        )

    def _create_vars(self) -> None:
        self.vars: dict[str, tk.StringVar] = {
            "game_dir": tk.StringVar(),
            "game_exe": tk.StringVar(),
            "game_name": tk.StringVar(),
            "version": tk.StringVar(value="1.0.0"),
            "publisher": tk.StringVar(),
            "install_folder": tk.StringVar(),
            "installer_name": tk.StringVar(),
            "output_dir": tk.StringVar(),
            "compression": tk.StringVar(value=CompressionLevel.BALANCED.value),
            "brand_color": tk.StringVar(value=DEFAULT_ACCENT),
            "icon_file": tk.StringVar(),
            "wizard_image": tk.StringVar(),
            "small_image": tk.StringVar(),
            "welcome_title": tk.StringVar(),
            "welcome_text": tk.StringVar(),
            "license_file": tk.StringVar(),
            "music_file": tk.StringVar(),
            "iscc_path": tk.StringVar(),
        }
        self.bools: dict[str, tk.BooleanVar] = {
            "verify_archive": tk.BooleanVar(value=True),
            "music_loop": tk.BooleanVar(value=True),
            "music_autostart": tk.BooleanVar(value=True),
            "start_menu_shortcut": tk.BooleanVar(value=True),
            "desktop_shortcut": tk.BooleanVar(value=False),
            "launch_after_install": tk.BooleanVar(value=True),
        }
        self.volume_var = tk.DoubleVar(value=40.0)
        self.volume_label_var = tk.StringVar(value="40%")
        self.music_level_var = tk.StringVar(value=_music_level_label(DEFAULT_MP3_LEVEL))
        self.music_level_help_var = tk.StringVar()
        self.stage_var = tk.StringVar(value="Ready to build.")
        self.percent_var = tk.StringVar(value="0%")
        self.installer_preview_var = tk.StringVar()
        self.music_summary_var = tk.StringVar()
        self.iscc_status_var = tk.StringVar()
        self.arc_status_var = tk.StringVar()
        self.sidebar_iscc_var = tk.StringVar()
        self.sidebar_arc_var = tk.StringVar()
        self.update_notice_var = tk.StringVar()
        self.summary_vars: dict[str, tk.StringVar] = {}

    # ------------------------------------------------------------------ helpers

    def _label(self, parent: tk.Misc, text: str = "", role: str = "body_medium", *,
               fg: str | None = None, bg: str | None = None, **kw) -> tk.Label:
        if bg is None:
            bg = parent_bg(parent)
        font = kw.pop("font", self._font(role))
        return tk.Label(parent, text=text, font=font, fg=fg or COLORS.on_surface,
                        bg=bg, **kw)

    @staticmethod
    def _fit_wrap(label: tk.Label, min_wrap: int = 120) -> tk.Label:
        """Let a packed or gridded label wrap to its allocated width."""
        label.configure(width=1)

        def adjust(event: tk.Event) -> None:
            wrap = max(min_wrap, int(event.width))
            if int(float(label.cget("wraplength") or 0)) != wrap:
                label.configure(wraplength=wrap)

        label.bind("<Configure>", adjust, add="+")
        return label

    def _button(self, parent: tk.Misc, text: str, command: Callable[[], None], *,
                kind: str = "filled", compact: bool = False,
                parent_bg_color: str | None = None) -> M3Button:
        return M3Button(
            parent, text, command, kind=kind, compact=compact,
            parent_bg_color=parent_bg_color or parent_bg(parent),
            font=self._font("label_medium" if compact else "label_large"),
        )

    @staticmethod
    def _set_enabled(button: M3Button, enabled: bool) -> None:
        button.set_enabled(enabled)

    def _field(self, parent: tk.Misc, label: str, var: tk.StringVar, *,
               helper: str = "", dense: bool = False) -> M3TextField:
        return M3TextField(
            parent, label, var, helper=helper, dense=dense,
            font=self._font("body_large"),
            label_font=self._font("label_small"), helper_font=self._font("body_small"),
        )

    # ------------------------------------------------------------------ layout

    def _build_layout(self) -> None:
        self._build_rail()
        self.main = tk.Frame(self.root, bg=COLORS.surface)
        self.main.pack(side="left", fill="both", expand=True)
        self._build_topbar()
        self._build_update_notice()
        self.content = ScrollableFrame(self.main, bg=COLORS.surface)
        self.content.pack(side="top", fill="both", expand=True, padx=SPACE["xxl"], pady=(6, 0))
        self.pages = [tk.Frame(self.content.inner, bg=COLORS.surface) for _ in STEP_NAMES]
        self._build_game_page(self.pages[0])
        self._build_compression_page(self.pages[1])
        self._build_branding_page(self.pages[2])
        self._build_shortcuts_page(self.pages[3])
        self._build_build_page(self.pages[4])
        # Built after the pages so Tab order runs top bar, page controls, footer.
        self._build_footer()
        self.content.bind_wheel()

    def _ui_scale(self) -> float:
        try:
            scaling = float(self.root.tk.call("tk", "scaling"))
        except (tk.TclError, ValueError):
            scaling = 96.0 / 72.0
        ratio = scaling / (96.0 / 72.0)
        if ratio < 1.12:
            return 1.0
        return min(ratio, 2.5)

    def _build_rail(self) -> None:
        scale = self._ui_scale()
        compact_scale = min(scale, 1.4)
        icon_scale = min(scale, 1.75)
        rail_bg = COLORS.surface_container_low
        logo_size = max(34, round(34 * min(scale, 1.55)))
        brand_pad_x = max(14, round(14 * compact_scale))
        brand_gap = max(7, round(7 * compact_scale))
        title_font = tkfont.Font(root=self.root, font=self._font("title_large"))
        brand_width = brand_pad_x * 2 + logo_size + brand_gap + title_font.measure("PackIt")
        rail_width = max(RAIL_WIDTH, round(RAIL_WIDTH * min(scale, 1.6)), brand_width)
        if scale > 1.0:
            rail_width += 18
        self.rail_width = rail_width

        rail = tk.Frame(self.root, bg=rail_bg, width=rail_width)
        rail.pack(side="left", fill="y")
        rail.pack_propagate(False)
        self.rail = rail
        self._rail_scrollbar_visible = False
        self.rail_canvas = tk.Canvas(
            rail, bg=rail_bg, highlightthickness=0, bd=0, width=rail_width, yscrollincrement=20,
        )
        self.rail_scrollbar = ttk.Scrollbar(
            rail, orient="vertical", command=self.rail_canvas.yview, style="M3.Vertical.TScrollbar",
        )
        self.rail_canvas.pack(side="left", fill="both", expand=True)
        self.rail_inner = tk.Frame(self.rail_canvas, bg=rail_bg)
        self._rail_window = self.rail_canvas.create_window(
            (0, 0), window=self.rail_inner, anchor="nw", width=rail_width,
        )
        self.rail_canvas.configure(yscrollcommand=self.rail_scrollbar.set)
        self.rail_inner.bind("<Configure>", self._on_rail_inner_configure)
        self.rail_canvas.bind("<Configure>", self._on_rail_canvas_configure)

        brand = tk.Frame(self.rail_inner, bg=rail_bg)
        brand.pack(fill="x", padx=brand_pad_x,
                   pady=(round(22 * min(scale, 1.3)), round(16 * min(scale, 1.3))))
        logo: tk.Label | tk.Canvas
        primary_rgb = tuple(int(COLORS.primary[i:i + 2], 16) for i in (1, 3, 5))
        try:
            icon = make_default_icon(primary_rgb).resize((logo_size, logo_size), Image.LANCZOS)
            self._rail_logo_photo = ImageTk.PhotoImage(icon)
            logo = tk.Label(brand, image=self._rail_logo_photo, bg=rail_bg, bd=0)
            logo.pack(side="left")
        except Exception:
            logo = tk.Canvas(brand, width=logo_size, height=logo_size, bg=rail_bg, highlightthickness=0)
            logo.pack(side="left")
            round_rect(logo, 1, 1, logo_size - 1, logo_size - 1, 9, fill=COLORS.primary, outline="")
        self._label(brand, "PackIt", "title_large", bg=rail_bg).pack(side="left", padx=(brand_gap, 0))

        dest_pad = max(6, round(6 * min(scale, 1.5)))
        destinations = tk.Frame(self.rail_inner, bg=rail_bg)
        destinations.pack(fill="x", padx=dest_pad, pady=(4, 0))
        active_font = self._font("label_medium")
        idle_font = (self.family, TYPE_SCALE["label_medium"][0], "normal")
        label_h = max(
            tkfont.Font(root=self.root, font=idle_font).metrics("linespace"),
            tkfont.Font(root=self.root, font=active_font).metrics("linespace"),
        )
        icon_size = max(24, round(24 * icon_scale))
        row_h = max(66, icon_size + label_h + 30)
        row_pady = max(2, round(3 * compact_scale))
        for index, (name, key) in enumerate(zip(STEP_NAMES, STEP_KEYS)):
            canvas = tk.Canvas(destinations, width=1, height=row_h, bg=rail_bg,
                               highlightthickness=0, bd=0, takefocus=1, cursor="hand2")
            canvas.pack(fill="x", pady=row_pady)
            inactive_photo = ImageTk.PhotoImage(draw_step_icon(key, COLORS.on_surface_variant, icon_size))
            active_photo = ImageTk.PhotoImage(draw_step_icon(key, COLORS.primary, icon_size))
            self._rail_photos.extend((inactive_photo, active_photo))
            indicator = canvas.create_polygon(0, 0, 0, 0, 0, 0, smooth=True, splinesteps=24,
                                              fill=rail_bg, outline="")
            icon_item = canvas.create_image(0, 0, image=inactive_photo, anchor="center")
            label_item = canvas.create_text(0, 0, text=name, font=idle_font,
                                            fill=COLORS.on_surface_variant, anchor="center")
            focus_item = canvas.create_polygon(0, 0, 0, 0, 0, 0, smooth=True, splinesteps=24,
                                               fill="", outline=COLORS.primary, width=2, state="hidden")
            canvas.tag_raise(focus_item)
            item: dict[str, object] = {
                "canvas": canvas, "indicator": indicator, "icon": icon_item, "label": label_item,
                "focus": focus_item, "active_photo": active_photo, "inactive_photo": inactive_photo,
                "active_font": active_font, "idle_font": idle_font, "height": row_h,
                "icon_size": icon_size, "label_h": label_h, "icon_scale": icon_scale,
            }
            canvas.bind("<Configure>", lambda event, it=item: self._layout_rail_item(it, event.width))
            canvas.bind("<Button-1>", lambda _e, i=index, c=canvas: self._activate_rail(i, c))
            canvas.bind("<Return>", lambda _e, i=index, c=canvas: self._activate_rail_key(i, c))
            canvas.bind("<space>", lambda _e, i=index, c=canvas: self._activate_rail_key(i, c))
            canvas.bind("<FocusIn>", lambda _e, it=focus_item, c=canvas: c.itemconfigure(it, state="normal"))
            canvas.bind("<FocusOut>", lambda _e, it=focus_item, c=canvas: c.itemconfigure(it, state="hidden"))
            self.rail_items.append(item)
            self._layout_rail_item(item, rail_width - dest_pad * 2)

        bottom_pad = max(12, round(12 * compact_scale))
        bottom = tk.Frame(self.rail_inner, bg=rail_bg)
        bottom.pack(side="bottom", fill="x", padx=bottom_pad, pady=(8, round(16 * compact_scale)))
        mark_size = max(16, round(16 * min(scale, 1.5)))
        status_wrap = max(82, rail_width - bottom_pad * 2 - mark_size - 10)
        status_rows = []
        for key, var in (("iscc", self.sidebar_iscc_var), ("arc", self.sidebar_arc_var)):
            row = tk.Frame(bottom, bg=rail_bg)
            row.pack(fill="x", pady=(0, round(8 * min(scale, 1.3))))
            mark = StatusMark(row, size=mark_size, state="neutral", bg_color=rail_bg)
            mark.pack(side="left", anchor="n", pady=(1, 0))
            lbl = tk.Label(row, textvariable=var, font=self._font("label_small"),
                           fg=COLORS.on_surface_variant, bg=rail_bg, justify="left",
                           anchor="w", wraplength=status_wrap)
            lbl.pack(side="left", fill="x", expand=True, padx=(6, 0))
            status_rows.append((key, mark, lbl))
        self._rail_marks = {key: mark for key, mark, _lbl in status_rows}
        self._rail_status_labels = {key: lbl for key, _mark, lbl in status_rows}
        self._label(bottom, f"PackIt {__version__}  GPLv3", "label_small",
                    fg=COLORS.on_surface_variant, bg=rail_bg, anchor="w").pack(fill="x", pady=(4, 0))
        self.about_btn = self._button(bottom, "About", self._open_about, kind="text", compact=True)
        self.about_btn.pack(anchor="w", pady=(8, 0))
        self._bind_rail_wheel()

    def _on_rail_inner_configure(self, _event: tk.Event | None = None) -> None:
        self._sync_rail_scroll()

    def _on_rail_canvas_configure(self, _event: tk.Event) -> None:
        self._sync_rail_scroll()

    def _sync_rail_scroll(self) -> None:
        canvas_w = max(1, self.rail_canvas.winfo_width())
        canvas_h = max(1, self.rail_canvas.winfo_height())
        required_h = self.rail_inner.winfo_reqheight()
        needed = required_h > canvas_h + 1
        if needed and not self._rail_scrollbar_visible:
            self.rail_scrollbar.pack(side="right", fill="y")
            self._rail_scrollbar_visible = True
        elif not needed and self._rail_scrollbar_visible:
            self.rail_scrollbar.pack_forget()
            self._rail_scrollbar_visible = False
            self.rail_canvas.yview_moveto(0.0)
        window_h = max(canvas_h, required_h)
        current_w = int(float(self.rail_canvas.itemcget(self._rail_window, "width") or 0))
        current_h = int(float(self.rail_canvas.itemcget(self._rail_window, "height") or 0))
        if current_w != canvas_w:
            self.rail_canvas.itemconfigure(self._rail_window, width=canvas_w)
        if current_h != window_h:
            self.rail_canvas.itemconfigure(self._rail_window, height=window_h)
        self.rail_canvas.configure(scrollregion=(0, 0, canvas_w, window_h))

    def _layout_rail_item(self, item: dict[str, object], width: int) -> None:
        canvas = item["canvas"]
        assert isinstance(canvas, tk.Canvas)
        width = max(int(width), 40)
        height = int(item["height"])
        icon_size = int(item["icon_size"])
        label_h = int(item["label_h"])
        icon_scale = float(item["icon_scale"])
        cx = width / 2
        top = 5
        pill_h = icon_size + 12
        pill_w = max(round(72 * min(icon_scale, 1.5)), icon_size + 32)
        canvas.coords(item["indicator"], *_rail_round_points(
            cx - pill_w / 2, top, cx + pill_w / 2, top + pill_h, pill_h / 2,
        ))
        canvas.coords(item["icon"], cx, top + pill_h / 2)
        canvas.coords(item["label"], cx, top + pill_h + 4 + label_h / 2)
        margin = 4
        canvas.coords(item["focus"], *_rail_round_points(
            margin, 2, width - margin, height - 2, min(18 * icon_scale, (height - 4) / 2),
        ))

    def _bind_rail_wheel(self) -> None:
        def walk(widget: tk.Misc) -> None:
            widget.bind("<MouseWheel>", self._on_rail_mousewheel, add="+")
            widget.bind("<Button-4>", self._on_rail_mousewheel, add="+")
            widget.bind("<Button-5>", self._on_rail_mousewheel, add="+")
            for child in widget.winfo_children():
                walk(child)

        walk(self.rail_inner)

    def _on_rail_mousewheel(self, event: tk.Event) -> str | None:
        if self.rail_inner.winfo_reqheight() <= self.rail_canvas.winfo_height() + 1:
            return None
        if getattr(event, "num", None) == 4:
            step = -1
        elif getattr(event, "num", None) == 5:
            step = 1
        else:
            step = -1 if event.delta > 0 else 1
        self.rail_canvas.yview_scroll(step, "units")
        return "break"

    def _activate_rail(self, index: int, canvas: tk.Canvas) -> None:
        canvas.focus_set()
        self._on_step_click(index)

    def _activate_rail_key(self, index: int, canvas: tk.Canvas) -> str:
        self._on_step_click(index)
        return "break"

    def _refresh_rail(self) -> None:
        rail_bg = COLORS.surface_container_low
        for index, item in enumerate(self.rail_items):
            active = index == self.current
            canvas = item["canvas"]
            assert isinstance(canvas, tk.Canvas)
            canvas.itemconfigure(item["indicator"], fill=COLORS.secondary_container if active else rail_bg)
            canvas.itemconfigure(item["icon"], image=item["active_photo"] if active else item["inactive_photo"])
            canvas.itemconfigure(
                item["label"],
                fill=COLORS.on_surface if active else COLORS.on_surface_variant,
                font=item["active_font"] if active else item["idle_font"],
            )

    def _build_topbar(self) -> None:
        top = tk.Frame(self.main, bg=COLORS.surface)
        top.pack(fill="x", padx=SPACE["xxl"], pady=(20, 6))
        titles = tk.Frame(top, bg=COLORS.surface)
        titles.pack(side="left", fill="x", expand=True)
        self.heading_lbl = self._label(titles, "", "headline", anchor="w", justify="left")
        self.heading_lbl.pack(fill="x")
        self.subheading_lbl = self._label(titles, "", "body_medium", fg=COLORS.on_surface_variant,
                                          anchor="w", justify="left", wraplength=320)
        self._fit_wrap(self.subheading_lbl)
        self.subheading_lbl.pack(fill="x", pady=(1, 0))

        actions = tk.Frame(top, bg=COLORS.surface)
        actions.pack(side="right", anchor="n")
        self.open_btn = self._button(actions, "Open project", self._on_open_project, kind="text", compact=True)
        self.open_btn.pack(side="left")
        self.save_btn = self._button(actions, "Save project", self._on_save_project, kind="text", compact=True)
        self.save_btn.pack(side="left", padx=(2, 0))

    def _build_update_notice(self) -> None:
        bg = COLORS.primary_container
        self.update_notice = tk.Frame(self.main, bg=bg)
        body = tk.Frame(self.update_notice, bg=bg)
        body.pack(fill="x", padx=SPACE["lg"], pady=SPACE["sm"])
        self.update_notice_lbl = self._label(
            body, "", "body_medium", fg=COLORS.on_primary_container, bg=bg,
            textvariable=self.update_notice_var, justify="left", anchor="w", wraplength=260,
        )
        self._fit_wrap(self.update_notice_lbl)
        self.update_notice_lbl.pack(side="left", fill="x", expand=True)
        self.update_notice_dismiss_btn = self._button(
            body, "Dismiss", self._dismiss_update_notice, kind="text", compact=True,
            parent_bg_color=bg,
        )
        self.update_notice_dismiss_btn.pack(side="right", padx=(SPACE["xs"], 0))
        self.update_notice_open_btn = self._button(
            body, "Open download page", self._open_startup_update_page, kind="text",
            compact=True, parent_bg_color=bg,
        )
        self.update_notice_open_btn.pack(side="right", padx=(SPACE["sm"], 0))

    def _build_footer(self) -> None:
        footer = tk.Frame(self.main, bg=COLORS.surface)
        footer.pack(side="bottom", fill="x", padx=SPACE["xxl"], pady=(8, 16), before=self.content)
        self.step_lbl = self._label(footer, "", "label_medium", fg=COLORS.on_surface_variant)
        self.step_lbl.pack(side="left")
        self.next_btn = self._button(footer, "Next", self._next, kind="filled")
        self.next_btn.pack(side="right")
        self.back_btn = self._button(footer, "Back", self._back, kind="outlined")
        self.back_btn.pack(side="right", padx=(0, 8))

    # ------------------------------------------------------------------ page 0: game

    def _form_field(self, parent: tk.Frame, row: int, col: int, label: str, var: tk.StringVar, *,
                    helper: str = "", colspan: int = 1, browse_cmd: Callable[[], None] | None = None,
                    on_type: Callable[[], None] | None = None) -> M3TextField:
        wrap = tk.Frame(parent, bg=COLORS.surface)
        padx = (0, 14) if (col == 0 and colspan == 1) else (0, 0)
        wrap.grid(row=row, column=col, columnspan=colspan, sticky="ew", padx=padx, pady=(0, 12))
        line = tk.Frame(wrap, bg=COLORS.surface)
        line.pack(fill="x")
        field = self._field(line, label, var, helper=helper)
        field.pack(side="left", fill="x", expand=True)
        if browse_cmd is not None:
            browse = self._button(line, "Browse...", browse_cmd, kind="tonal", compact=True)
            browse.pack(side="left", anchor="n", padx=(8, 0), pady=(6, 0))
        if on_type is not None:
            field.entry.bind("<KeyRelease>", lambda _e: on_type())
        return field

    def _build_game_page(self, page: tk.Frame) -> None:
        form = tk.Frame(page, bg=COLORS.surface)
        form.pack(fill="x")
        form.columnconfigure(0, weight=1, uniform="game")
        form.columnconfigure(1, weight=1, uniform="game")

        self._form_field(
            form, 0, 0, "Game folder", self.vars["game_dir"],
            helper="Everything inside is compressed. PackIt never edits this folder.",
            browse_cmd=self._choose_game_dir, colspan=2,
        )
        self._form_field(
            form, 1, 0, "Game executable", self.vars["game_exe"],
            helper="Relative to the game folder, for example bin\\game.exe.",
            browse_cmd=self._choose_game_exe, colspan=2,
        )
        self._form_field(form, 2, 0, "Game title", self.vars["game_name"],
                         helper="Shown in the installer and shortcuts.")
        self._form_field(form, 2, 1, "Version", self.vars["version"],
                         helper="For example 1.0.0 or 2.3.4-beta.")
        self._form_field(form, 3, 0, "Publisher", self.vars["publisher"],
                         helper="Optional. Defaults to the game title.")
        self._form_field(form, 3, 1, "Install folder name", self.vars["install_folder"],
                         helper="Folder name under Program Files.", on_type=self._mark_folder_touched)
        self._form_field(form, 4, 0, "Installer file name", self.vars["installer_name"],
                         helper="Saved as <name>.exe. The .exe ending is optional.",
                         on_type=self._mark_installer_touched)
        self._form_field(form, 4, 1, "Output folder", self.vars["output_dir"],
                         helper="Where the finished installer is saved.",
                         browse_cmd=self._choose_output_dir)

        panel = tk.Frame(page, bg=COLORS.surface_container_low)
        panel.pack(fill="x", pady=(2, 0))
        body = tk.Frame(panel, bg=COLORS.surface_container_low)
        body.pack(fill="x", padx=SPACE["lg"], pady=SPACE["md"])
        self._label(body, "Installer file", "label_medium", fg=COLORS.primary,
                    bg=COLORS.surface_container_low).pack(anchor="w")
        preview_lbl = self._label(body, textvariable=self.installer_preview_var, role="body_large",
                                  bg=COLORS.surface_container_low, justify="left", anchor="w",
                                  wraplength=320, font=(self.family, TYPE_SCALE["body_large"][0], "bold"))
        self._fit_wrap(preview_lbl)
        preview_lbl.pack(fill="x", anchor="w", pady=(1, 2))
        panel_note = self._label(
            body,
            "The game folder is only read. PackIt builds in a temporary folder and removes it after every build.",
            "body_small", fg=COLORS.on_surface_variant, bg=COLORS.surface_container_low,
            justify="left", anchor="w", wraplength=320,
        )
        self._fit_wrap(panel_note)
        panel_note.pack(fill="x", anchor="w")

    def _mark_folder_touched(self) -> None:
        self._folder_touched = True

    def _mark_installer_touched(self) -> None:
        self._installer_touched = True

    def _choose_game_dir(self) -> None:
        current = self.vars["game_dir"].get().strip()
        initial = current if current and Path(current).expanduser().is_dir() else str(Path.home())
        folder = filedialog.askdirectory(parent=self.root, title="Choose your game folder", initialdir=initial, mustexist=True)
        if not folder:
            return
        chosen = Path(folder)
        self.vars["game_dir"].set(str(chosen))
        game_exe = self.vars["game_exe"].get().strip()
        if not game_exe or not (chosen / Path(game_exe.replace("\\", "/"))).is_file():
            self.vars["game_exe"].set(self._guess_game_exe(chosen))

    @staticmethod
    def _guess_game_exe(folder: Path) -> str:
        try:
            exes = [item for item in folder.iterdir() if item.is_file() and item.suffix.lower() == ".exe"]
        except OSError:
            return ""
        if not exes:
            return ""
        noisy = ("unins", "setup", "install", "crash", "redist", "vcredist", "dxsetup", "uninstall")

        def score(item: Path) -> tuple[bool, int, str]:
            lower = item.stem.lower()
            return (any(word in lower for word in noisy), len(lower), lower)

        return min(exes, key=score).name

    def _choose_game_exe(self) -> None:
        game_dir_text = self.vars["game_dir"].get().strip()
        game_dir = Path(game_dir_text).expanduser() if game_dir_text else None
        if game_dir is None or not game_dir.is_dir():
            messagebox.showwarning("Choose the game folder first", "Choose the game folder before you choose the game executable.", parent=self.root)
            return
        chosen = filedialog.askopenfilename(
            parent=self.root, title="Choose the game executable", initialdir=str(game_dir),
            filetypes=[("Programs", "*.exe"), ("All files", "*.*")],
        )
        if not chosen:
            return
        try:
            relative = Path(chosen).resolve().relative_to(game_dir.resolve())
        except (ValueError, OSError):
            messagebox.showwarning(
                "Inside the game folder",
                "Choose an .exe that is inside the game folder. PackIt compresses only that folder.",
                parent=self.root,
            )
            return
        self.vars["game_exe"].set(str(relative).replace("/", "\\"))

    def _choose_output_dir(self) -> None:
        current = self.vars["output_dir"].get().strip()
        initial = current if current and Path(current).expanduser().is_dir() else str(Path.home())
        folder = filedialog.askdirectory(parent=self.root, title="Choose the output folder", initialdir=initial, mustexist=False)
        if not folder:
            return
        candidate = Path(folder).expanduser()
        game_dir_text = self.vars["game_dir"].get().strip()
        if game_dir_text and Path(game_dir_text).expanduser().is_dir():
            try:
                candidate.resolve().relative_to(Path(game_dir_text).expanduser().resolve())
                inside = True
            except (ValueError, OSError):
                inside = False
            if inside:
                messagebox.showwarning(
                    "Keep the game folder clean",
                    "Choose an output folder outside the game folder. PackIt never writes inside the game folder.",
                    parent=self.root,
                )
                return
        self.vars["output_dir"].set(str(candidate))

    # ------------------------------------------------------------------ page 1: compression

    def _build_compression_page(self, page: tk.Frame) -> None:
        panel = tk.Frame(page, bg=COLORS.surface_container_low)
        panel.pack(fill="x")
        levels = list(CompressionLevel)
        self.level_cards: dict[str, M3RadioRow] = {}
        for index, level in enumerate(levels):
            current = self.vars["compression"].get()
            row = M3RadioRow(
                panel, level.value, level.title, level.description, level.badge,
                command=self._select_level, selected=level.value == current,
                recommended=level is CompressionLevel.BALANCED,
                font=self._font("title_medium"), desc_font=self._font("body_small"),
                label_font=self._font("label_medium"),
            )
            row.pack(fill="x")
            if index < len(levels) - 1:
                tk.Frame(panel, bg=COLORS.outline_variant, height=1).pack(fill="x", padx=SPACE["lg"])
            self.level_cards[level.value] = row

        self.insane_warning = self._label(
            page,
            "Insane uses srep64 plus LZMA with a 512 MB dictionary. A build can need 6 to 8 GB of RAM, "
            "extra temporary disk space and several times longer than Maximum. The installer needs "
            "about 1 GB of RAM while it unpacks the game.",
            "body_small", fg=COLORS.on_warning_container, bg=COLORS.warning_container,
            justify="left", anchor="w", wraplength=320, padx=12, pady=8,
        )
        self._fit_wrap(self.insane_warning)

        compression_note = self._label(
            page,
            "FreeArc stores the whole game folder in one solid archive, and nothing in the folder changes. "
            "Inno Setup then wraps that archive in a Windows installer with your branding and music. "
            "PackIt removes its temporary build folder after every build, including failed and cancelled builds.",
            "body_medium", fg=COLORS.on_surface_variant, justify="left", anchor="w", wraplength=320,
        )
        self._fit_wrap(compression_note)
        compression_note.pack(fill="x", pady=(16, 10))
        self.verify_check = M3Check(
            page, "Check the archive with FreeArc before compiling", self.bools["verify_archive"],
            description="Adds a short verification pass and catches damaged archives before Inno Setup runs.",
            bg_color=COLORS.surface, hover_bg=COLORS.surface_container_low,
            font=self._font("body_medium"), desc_font=self._font("body_small"),
            padx=0, pady=4, wraplength=320,
        )
        self.verify_check.pack(fill="x")
        self._refresh_level_cards()

    def _select_level(self, value: str) -> None:
        self.vars["compression"].set(value)
        self._refresh_level_cards()

    def _refresh_level_cards(self) -> None:
        if not hasattr(self, "level_cards"):
            return
        selected = self.vars["compression"].get()
        for value, row in self.level_cards.items():
            row.set_selected(value == selected)
        warning = getattr(self, "insane_warning", None)
        if warning is not None:
            if selected == CompressionLevel.INSANE.value:
                if not warning.winfo_manager():
                    warning.pack(fill="x", pady=(12, 0), before=self.verify_check)
            else:
                warning.pack_forget()

    # ------------------------------------------------------------------ page 2: branding & music

    def _build_branding_page(self, page: tk.Frame) -> None:
        page.rowconfigure(0, weight=1)
        page.columnconfigure(0, weight=1)
        page.columnconfigure(1, weight=0, minsize=344)
        left = tk.Frame(page, bg=COLORS.surface)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 24))
        right = tk.Frame(page, bg=COLORS.surface)
        right.grid(row=0, column=1, sticky="nsew")
        self._build_branding_form(left)
        self._build_preview(right)
        self._branding_left = left
        self._branding_right = right
        self._branding_stacked = False
        page.bind("<Configure>", self._layout_branding_page)

    def _layout_branding_page(self, event: tk.Event) -> None:
        if not hasattr(self, "_branding_left"):
            return
        width = int(event.width)
        if width <= 1:
            return
        required = self._branding_left.winfo_reqwidth() + self._branding_right.winfo_reqwidth() + 24
        stacked = width < required
        if stacked == self._branding_stacked:
            return
        self._branding_stacked = stacked
        page = self.pages[2]
        if stacked:
            page.rowconfigure(0, weight=0)
            page.rowconfigure(1, weight=0)
            page.columnconfigure(1, weight=0, minsize=0)
            self._branding_left.grid_configure(
                row=0, column=0, columnspan=2, sticky="nsew", padx=0, pady=(0, 16),
            )
            self._branding_right.grid_configure(
                row=1, column=0, columnspan=2, sticky="nw", padx=0, pady=0,
            )
        else:
            page.rowconfigure(0, weight=1)
            page.rowconfigure(1, weight=0)
            page.columnconfigure(1, weight=0, minsize=344)
            self._branding_left.grid_configure(
                row=0, column=0, columnspan=1, sticky="nsew", padx=(0, 24), pady=0,
            )
            self._branding_right.grid_configure(
                row=0, column=1, columnspan=1, sticky="nsew", padx=0, pady=0,
            )

    def _asset_row(self, parent: tk.Frame, title: str, var_name: str,
                   browse_cmd: Callable[[], None], from_exe: bool = False) -> M3TextField:
        row = tk.Frame(parent, bg=COLORS.surface)
        row.pack(fill="x", pady=(0, 6))
        field = self._field(row, title, self.vars[var_name], dense=True)
        field.pack(side="left", fill="x", expand=True)
        browse = self._button(row, "Browse...", browse_cmd, kind="tonal", compact=True)
        browse.pack(side="left", anchor="n", padx=(8, 0), pady=(4, 0))
        if from_exe:
            use_exe = self._button(
                row, "Use game .exe", lambda name=var_name: self._use_game_exe_icon(name),
                kind="tonal", compact=True,
            )
            use_exe.pack(side="left", anchor="n", padx=(8, 0), pady=(4, 0))
        clear = self._button(row, "Clear", lambda name=var_name: self.vars[name].set(""),
                             kind="text", compact=True)
        clear.pack(side="left", anchor="n", padx=(2, 0), pady=(4, 0))
        return field

    def _build_branding_form(self, left: tk.Frame) -> None:
        self._label(left, "Artwork", "title_medium").pack(anchor="w")
        self._label(
            left,
            "Images are fitted without cropping. Empty fields use the built-in art. Side art looks best near 164:314. "
            "Choose the game .exe to use its highest quality icon for the installer icon or header logo.",
            "body_small", fg=COLORS.on_surface_variant, justify="left", anchor="w", wraplength=470,
        ).pack(anchor="w", pady=(2, 8))

        self._asset_row(left, "Installer icon", "icon_file", lambda: self._pick_asset("icon_file", "Choose an installer icon", [
            ("Icon or image", "*.ico *.png *.jpg *.jpeg *.bmp *.webp *.gif"), ("Programs", "*.exe"), ("All files", "*.*"),
        ]), from_exe=True)
        self._asset_row(left, "Wizard side artwork", "wizard_image", lambda: self._pick_asset("wizard_image", "Choose tall side artwork", [
            ("Images", "*.png *.jpg *.jpeg *.bmp *.webp *.gif"), ("All files", "*.*"),
        ]))
        self._asset_row(left, "Small header logo", "small_image", lambda: self._pick_asset("small_image", "Choose a small header logo", [
            ("Images", "*.png *.jpg *.jpeg *.bmp *.webp *.gif"), ("Programs", "*.exe"), ("All files", "*.*"),
        ]), from_exe=True)
        self._asset_row(left, "License file", "license_file", lambda: self._pick_asset("license_file", "Choose a license file", [
            ("License text", "*.txt *.rtf"), ("All files", "*.*"),
        ]))

        color_block = tk.Frame(left, bg=COLORS.surface)
        color_block.pack(fill="x", pady=(2, 2))
        color_line = tk.Frame(color_block, bg=COLORS.surface)
        color_line.pack(fill="x")
        self._label(color_line, "Brand color", "label_large").pack(side="left")
        self.color_swatch = M3Swatch(
            color_line, DEFAULT_ACCENT, "Current brand color", selected=True,
            command=lambda _color: self._pick_color(),
        )
        self.color_swatch.pack(side="left", padx=(12, 0))
        self.color_hex_lbl = self._label(color_line, DEFAULT_ACCENT.upper(), "title_small")
        self.color_hex_lbl.pack(side="left", padx=(8, 6))
        pick = self._button(color_line, "Pick color...", self._pick_color, kind="text", compact=True)
        pick.pack(side="left")

        preset_line = tk.Frame(color_block, bg=COLORS.surface)
        preset_line.pack(fill="x", pady=(8, 0))
        self._label(preset_line, "Preset colors", "label_medium",
                    fg=COLORS.on_surface_variant).pack(side="left", padx=(0, 8))
        self.preset_swatches: dict[str, dict[str, object]] = {}
        for name, value in PRESET_COLORS.items():
            item = tk.Frame(preset_line, bg=COLORS.surface)
            item.pack(side="left", padx=(0, 10))
            swatch = M3Swatch(item, value, name, selected=False, command=self._set_color, size=36)
            swatch.pack()
            name_lbl = tk.Label(item, text=name, font=self._font("label_small"),
                                fg=COLORS.on_surface_variant, bg=COLORS.surface, cursor="hand2")
            name_lbl.pack(pady=(2, 0))
            name_lbl.bind("<Button-1>", lambda _e, c=value, s=swatch: self._choose_preset(c, s))
            self.preset_swatches[name] = {"swatch": swatch, "label": name_lbl, "color": value}

        tk.Frame(left, bg=COLORS.outline_variant, height=1).pack(fill="x", pady=(6, 8))
        self._label(left, "Welcome page", "title_medium").pack(anchor="w")
        self._label(
            left,
            "Shown on the first setup page, beside the Wizard side artwork. Leave a field empty to use the default text.",
            "body_small", fg=COLORS.on_surface_variant, justify="left", anchor="w", wraplength=470,
        ).pack(anchor="w", pady=(2, 6))
        self.welcome_title_field = self._field(
            left, "Welcome heading", self.vars["welcome_title"],
            helper="Leave empty for: Welcome to (game title) Setup Wizard.",
        )
        self.welcome_title_field.pack(fill="x", pady=(0, 8))
        self.welcome_text_field = M3TextArea(
            left, "Welcome message", self.vars["welcome_text"], height=3,
            helper="The default message gives the game name, version and install advice.",
            font=self._font("body_medium"), label_font=self._font("label_small"),
            helper_font=self._font("body_small"),
        )
        self.welcome_text_field.pack(fill="x", pady=(0, 4))

        tk.Frame(left, bg=COLORS.outline_variant, height=1).pack(fill="x", pady=(6, 8))
        self._label(left, "Music", "title_medium").pack(anchor="w")
        self._label(
            left, "Choose an audio file. PackIt converts it to MP3 for the Welcome page.",
            "body_small", fg=COLORS.on_surface_variant, anchor="w", wraplength=470,
        ).pack(anchor="w", pady=(2, 6))
        self._asset_row(left, "Music file", "music_file", lambda: self._pick_asset("music_file", "Choose background music", [
            ("Audio files", "*.mp3 *.wav *.ogg *.flac *.m4a *.aac *.wma *.opus *.aiff *.aif *.mka"),
            ("All files", "*.*"),
        ]))

        quality_line = tk.Frame(left, bg=COLORS.surface)
        quality_line.pack(fill="x", pady=(0, 2))
        self._label(quality_line, "MP3 bitrate", "body_medium",
                    fg=COLORS.on_surface_variant).pack(side="left", padx=(0, 10))
        self.music_level_combo = ttk.Combobox(
            quality_line, textvariable=self.music_level_var,
            values=[_music_level_label(level) for level in range(MP3_LEVEL_COUNT)],
            state="readonly", width=12, font=self._font("body_medium"), style="M3.TCombobox",
        )
        self.music_level_combo.pack(side="left")
        self.play_sample_btn = self._button(
            quality_line, "Play sample", self._toggle_sample_playback, kind="tonal", compact=True
        )
        self.play_sample_btn.pack(side="left", padx=(8, 0))
        self.music_level_help_lbl = self._label(
            left, "", "body_small", fg=COLORS.on_surface_variant,
            textvariable=self.music_level_help_var, justify="left", anchor="w", wraplength=470,
        )
        self.music_level_help_lbl.pack(anchor="w", pady=(0, 6))

        settings = tk.Frame(left, bg=COLORS.surface)
        settings.pack(fill="x", pady=(0, 2))
        toggles = tk.Frame(settings, bg=COLORS.surface)
        toggles.pack(fill="x")
        self.loop_switch = M3Switch(toggles, "Loop", self.bools["music_loop"], font=self._font("body_medium"))
        self.loop_switch.pack(side="left", padx=(0, 20))
        self.auto_switch = M3Switch(toggles, "Start automatically", self.bools["music_autostart"], font=self._font("body_medium"))
        self.auto_switch.pack(side="left")
        volume_line = tk.Frame(settings, bg=COLORS.surface)
        volume_line.pack(fill="x", pady=(2, 0))
        self._label(volume_line, "Volume", "body_medium", fg=COLORS.on_surface_variant).pack(side="left", padx=(0, 10))
        scale = ttk.Scale(
            volume_line, from_=0, to=100, orient="horizontal", variable=self.volume_var,
            command=self._on_volume_scale, length=210, style="M3.Horizontal.TScale",
        )
        scale.pack(side="left")
        self._label(volume_line, "", "label_large", textvariable=self.volume_label_var,
                    width=4, anchor="w").pack(side="left", padx=(8, 0))

    def _choose_preset(self, color: str, swatch: M3Swatch) -> None:
        swatch.focus_set()
        self._set_color(color)

    def _build_preview(self, right: tk.Frame) -> None:
        panel = tk.Frame(right, bg=COLORS.surface_container_low)
        panel.pack(fill="both", expand=True)
        inner = tk.Frame(panel, bg=COLORS.surface_container_low)
        inner.pack(fill="x", padx=12, pady=12)
        bg = COLORS.surface_container_low
        self._label(inner, "Welcome page preview", "title_medium", bg=bg).pack(anchor="w")
        self._label(inner, "Inno Setup modern style, scaled down.", "body_small",
                    fg=COLORS.on_surface_variant, bg=bg).pack(anchor="w", pady=(1, 0))

        # Inno Setup 6 base client is 497x360. The Welcome page is 314px high:
        # a 164x314 image on the left, text from x=176, and a button strip below.
        width, client_h = 300, 217
        content_h, side_w = 189, 99
        white = "#FFFFFF"
        text_color = "#171D1B"
        window = tk.Frame(
            inner, bg=white, highlightthickness=1, highlightbackground="#BEC9C5", bd=0,
        )
        window.pack(anchor="w", pady=(10, 10))
        title_bar = tk.Frame(window, bg=white, width=width, height=18)
        title_bar.pack(fill="x")
        title_bar.pack_propagate(False)
        self.preview_window_title = tk.Label(
            title_bar, text="Setup - Your Game", font=(self.family, -9),
            fg=text_color, bg=white, anchor="w",
        )
        self.preview_window_title.pack(side="left", fill="x", expand=True, padx=(6, 0))
        tk.Label(title_bar, text="X", font=(self.family, -9), fg="#5F6368",
                 bg=white).pack(side="right", padx=(0, 6))

        client = tk.Frame(window, bg=white, width=width, height=client_h)
        client.pack(fill="x")
        client.pack_propagate(False)

        page = tk.Frame(client, bg=white, width=width, height=content_h)
        page.pack(fill="x")
        page.pack_propagate(False)
        self.preview_side_box = tk.Frame(page, bg=COLORS.surface_container_highest,
                                         width=side_w, height=content_h)
        self.preview_side_box.pack(side="left", fill="y")
        self.preview_side_box.pack_propagate(False)
        self.preview_side = tk.Label(
            self.preview_side_box, bg=COLORS.surface_container_highest,
            fg=COLORS.on_surface_variant, font=(self.family, -9), wraplength=84,
            justify="center", bd=0,
        )
        self.preview_side.pack(fill="both", expand=True)

        text_area = tk.Frame(page, bg=white)
        text_area.pack(side="left", fill="both", expand=True, padx=(7, 12), pady=(10, 4))
        self.preview_title = tk.Label(
            text_area, text="Welcome to Your Game Setup Wizard",
            font=(self.family, -13, "bold"), fg=text_color, bg=white,
            justify="left", anchor="w", wraplength=178,
        )
        self.preview_title.pack(anchor="w")
        self.preview_body = tk.Label(
            text_area, text="", font=(self.family, -10), fg=text_color, bg=white,
            justify="left", anchor="w", wraplength=178,
        )
        self.preview_body.pack(anchor="w", pady=(6, 0))

        self.preview_music_row = tk.Frame(text_area, bg=white)
        self.preview_music_box = tk.Canvas(
            self.preview_music_row, width=11, height=11, bg=white,
            highlightthickness=0, bd=0,
        )
        self.preview_music_box.pack(side="left", anchor="n", pady=(1, 0))
        self.preview_music_lbl = tk.Label(
            self.preview_music_row, text="Play music during setup",
            font=(self.family, -10), fg=text_color, bg=white, anchor="w",
        )
        self.preview_music_lbl.pack(side="left", padx=(5, 0))

        tk.Frame(client, bg="#D4D4D4", height=1).pack(fill="x")
        nav = tk.Frame(client, bg="#F0F0F0", width=width, height=27)
        nav.pack(fill="x")
        nav.pack_propagate(False)
        self._preview_button(nav, "< Back", 149, 4, 46, 19, "#F0F0F0", "#DDDDDD", "#9A9A9A")
        self._preview_button(nav, "Next >", 196, 4, 46, 19, "#F3F3F3", "#0078D4", text_color)
        self._preview_button(nav, "Cancel", 248, 4, 46, 19, "#F3F3F3", "#B8B8B8", text_color)

        self._label(
            inner, "", "body_small", textvariable=self.music_summary_var, bg=bg,
            justify="left", anchor="w", wraplength=296,
        ).pack(fill="x", pady=(2, 0))

    def _preview_button(self, parent: tk.Frame, text: str, x: int, y: int, width: int,
                        height: int, bg: str, border: str, fg: str) -> None:
        tk.Label(
            parent, text=text, font=(self.family, -9), fg=fg, bg=bg, bd=0,
            highlightthickness=1, highlightbackground=border, highlightcolor=border,
        ).place(x=x, y=y, width=width, height=height)

    def _use_game_exe_icon(self, var_name: str) -> None:
        game_dir = self.vars["game_dir"].get().strip()
        game_exe = self.vars["game_exe"].get().strip()
        if not game_dir or not game_exe:
            messagebox.showwarning(
                "Choose the game executable first",
                "Choose the game folder and game executable before you use its icon.",
                parent=self.root,
            )
            return
        exe_path = Path(game_dir).expanduser() / Path(game_exe.replace("\\", "/"))
        if not exe_path.is_file():
            messagebox.showwarning(
                "Game executable not found",
                f"PackIt could not find {game_exe} in the game folder.",
                parent=self.root,
            )
            return
        try:
            check_image_file(exe_path)
        except AssetError as exc:
            messagebox.showwarning("Image problem", str(exc), parent=self.root)
            return
        self.vars[var_name].set(str(exe_path))

    def _pick_asset(self, var_name: str, title: str, filetypes: list[tuple[str, str]]) -> None:
        current = self.vars[var_name].get().strip()
        initial = ""
        if current:
            parent = Path(current).expanduser().parent
            if parent.is_dir():
                initial = str(parent)
        if not initial:
            game_dir = self.vars["game_dir"].get().strip()
            initial = game_dir if game_dir and Path(game_dir).expanduser().is_dir() else str(Path.home())
        chosen = filedialog.askopenfilename(parent=self.root, title=title, initialdir=initial, filetypes=filetypes)
        if not chosen:
            return
        self.vars[var_name].set(chosen)
        if var_name in {"icon_file", "wizard_image", "small_image"}:
            try:
                check_image_file(chosen)
            except AssetError as exc:
                messagebox.showwarning("Image problem", str(exc), parent=self.root)

    def _pick_color(self) -> None:
        current = self.vars["brand_color"].get().strip()
        initial = current if HEX_COLOR_RE.match(current) else DEFAULT_ACCENT
        _rgb, hex_color = colorchooser.askcolor(color=initial, parent=self.root, title="Choose brand color")
        if hex_color:
            self._set_color(hex_color)

    def _set_color(self, value: str) -> None:
        self.vars["brand_color"].set(value.upper())

    def _refresh_color_widgets(self) -> None:
        if not hasattr(self, "color_swatch"):
            return
        value = self.vars["brand_color"].get().strip()
        if HEX_COLOR_RE.match(value):
            self.color_swatch.set_color(value)
            self.color_hex_lbl.configure(text=value.upper(), fg=COLORS.on_surface)
            selected = value.upper()
        else:
            self.color_swatch.set_color(COLORS.surface_container_highest)
            self.color_hex_lbl.configure(text="Invalid hex", fg=COLORS.error)
            selected = ""
        for preset in self.preset_swatches.values():
            is_selected = str(preset["color"]).upper() == selected
            swatch = preset["swatch"]
            label = preset["label"]
            assert isinstance(swatch, M3Swatch) and isinstance(label, tk.Label)
            swatch.set_selected(is_selected)
            label.configure(fg=COLORS.on_surface if is_selected else COLORS.on_surface_variant)

    def _on_volume_scale(self, value: str) -> None:
        try:
            numeric = max(0.0, min(100.0, float(value)))
        except (TypeError, ValueError):
            return
        current = self._volume_value()
        if current is None or abs(current - numeric) > 1e-6:
            self.volume_var.set(numeric)
        self.volume_label_var.set(f"{int(round(numeric))}%")
        self._update_music_summary()

    def _selected_music_level(self) -> int:
        text = self.music_level_var.get().strip()
        try:
            bitrate = int(text.split(maxsplit=1)[0])
        except (IndexError, TypeError, ValueError):
            return DEFAULT_MP3_LEVEL
        try:
            return MP3_BITRATES_BY_LEVEL.index(bitrate)
        except ValueError:
            return DEFAULT_MP3_LEVEL

    def _update_music_level_help(self) -> None:
        if not hasattr(self, "music_level_help_var"):
            return
        bitrate = mp3_bitrate_for_level(self._selected_music_level())
        self.music_level_help_var.set(
            f"PackIt uses {bitrate} kbps CBR when it converts music. "
            "Play the sample to hear this bitrate."
        )

    def _on_music_level_changed(self, *_args) -> None:
        if self._loading:
            return
        self._stop_sample_playback()
        self._update_music_level_help()
        self._update_music_summary()

    def _on_music_file_changed(self, *_args) -> None:
        if self._loading:
            return
        self._stop_sample_playback()
        self._update_music_summary()

    def _stop_sample_playback(self) -> None:
        if self._sample_poll_id is not None:
            try:
                self.root.after_cancel(self._sample_poll_id)
            except tk.TclError:
                pass
            self._sample_poll_id = None
        self._sample_player.stop()
        self._playing_sample = None
        if hasattr(self, "play_sample_btn") and not self.destroyed:
            try:
                self.play_sample_btn.set_text("Play sample")
            except tk.TclError:
                pass

    def _poll_sample_playback(self) -> None:
        self._sample_poll_id = None
        if self._playing_sample is None or self.destroyed:
            return
        if self._sample_player.is_playing():
            self._sample_poll_id = self.root.after(300, self._poll_sample_playback)
            return
        self._playing_sample = None
        if hasattr(self, "play_sample_btn"):
            try:
                self.play_sample_btn.set_text("Play sample")
            except tk.TclError:
                pass

    def _toggle_sample_playback(self) -> None:
        level = self._selected_music_level()
        sample = sample_path_for_level(level)
        if self._playing_sample is not None:
            was_playing = self._playing_sample
            self._stop_sample_playback()
            if was_playing == sample:
                return
        if not sample.is_file():
            messagebox.showwarning(
                "Sample not found",
                f"The quality sample {sample.name} is not in the samples folder.\n\n"
                "Run the MP3 samples workflow to create it.",
                parent=self.root,
            )
            return
        try:
            self._sample_player.play(sample)
        except AudioPlaybackError as exc:
            self._stop_sample_playback()
            messagebox.showwarning("Could not play sample", str(exc), parent=self.root)
            return
        self._playing_sample = sample
        self.play_sample_btn.set_text("Stop")
        self._sample_poll_id = self.root.after(300, self._poll_sample_playback)

    def _update_music_summary(self) -> None:
        if not hasattr(self, "music_summary_var"):
            return
        path_text = self.vars["music_file"].get().strip()
        if not path_text:
            self.music_summary_var.set("Music: not added. The installer will be silent.")
            return
        path = Path(path_text).expanduser()
        volume_value = self._volume_value()
        volume = int(round(volume_value)) if volume_value is not None else 40
        if not path.is_file():
            self.music_summary_var.set(f"Music: {path.name} (file not found)")
            return
        try:
            size = format_bytes(path.stat().st_size)
        except OSError:
            size = ""
        mode = "Loops" if self.bools["music_loop"].get() else "Plays once"
        start = "starts on the Welcome page" if self.bools["music_autostart"].get() else "off until the player ticks it"
        bitrate = mp3_bitrate_for_level(self._selected_music_level())
        name = f"{path.name} (will convert to MP3)"
        quality = f"{bitrate} kbps CBR"
        detail = ", ".join(
            part for part in (name, size, quality, f"{mode}, {start}", f"volume {volume}%") if part
        )
        self.music_summary_var.set(f"Music: {detail}")

    def _volume_value(self) -> float | None:
        try:
            return float(self.volume_var.get())
        except (tk.TclError, ValueError):
            return None

    def _schedule_preview(self, *_args) -> None:
        if self._loading or not hasattr(self, "preview_side"):
            return
        if self._preview_after_id is not None:
            try:
                self.root.after_cancel(self._preview_after_id)
            except tk.TclError:
                pass
        self._preview_after_id = self.root.after(90, self._refresh_preview)

    def _draw_preview_checkbox(self, checked: bool) -> None:
        canvas = self.preview_music_box
        canvas.delete("all")
        if checked:
            canvas.create_rectangle(1, 1, 10, 10, fill="#0067C0", outline="#0067C0")
            canvas.create_line(3, 5, 5, 8, 8, 3, fill="#FFFFFF", width=2)
        else:
            canvas.create_rectangle(1, 1, 10, 10, fill="#FFFFFF", outline="#5F6368")

    def _refresh_preview(self) -> None:
        self._preview_after_id = None
        if not hasattr(self, "preview_side"):
            return
        config = self._collect_config()
        name = config.display_name
        version = config.version.strip()
        app_ver = f"{name} {version}".strip()
        self.preview_window_title.configure(text=f"Setup - {name}")
        custom_title = " ".join(config.welcome_title.split())
        self.preview_title.configure(text=custom_title or f"Welcome to {name} Setup Wizard")
        custom_text = config.welcome_text.replace("\r\n", "\n").replace("\r", "\n").strip()
        self.preview_body.configure(
            text=custom_text or (
                f"This will install {app_ver} on your computer.\n\n"
                "It is recommended that you close all other applications before continuing.\n\n"
                "Click Next to continue, or Cancel to exit Setup."
            )
        )
        music_path = config.music_file.strip()
        has_music = bool(music_path) and Path(music_path).expanduser().is_file()
        if has_music:
            self._draw_preview_checkbox(bool(config.music_autostart))
            if not self.preview_music_row.winfo_manager():
                self.preview_music_row.pack(anchor="w", pady=(10, 0))
        else:
            self.preview_music_row.pack_forget()
        placeholder = COLORS.surface_container_highest
        try:
            preview = load_preview(config)
            side = preview.wizard.resize((99, 189), Image.LANCZOS)
            self._preview_side_photo = ImageTk.PhotoImage(side)
            self.preview_side_box.configure(bg=placeholder)
            self.preview_side.configure(image=self._preview_side_photo, text="", bg=placeholder)
        except Exception as exc:  # A broken custom image must not break the wizard.
            self._preview_side_photo = None
            message = str(exc).strip().splitlines()[0][:90]
            self.preview_side_box.configure(bg=COLORS.error_container)
            self.preview_side.configure(
                image="", text=f"Preview unavailable\n\n{message}",
                bg=COLORS.error_container, fg=COLORS.on_error_container,
            )

    # ------------------------------------------------------------------ page 3: shortcuts

    def _build_shortcuts_page(self, page: tk.Frame) -> None:
        panel = tk.Frame(page, bg=COLORS.surface_container_low)
        panel.pack(fill="x")
        options = [
            ("Start Menu shortcut", "Adds the game and an uninstall shortcut to the Start Menu.", "start_menu_shortcut"),
            ("Desktop shortcut", "Places a shortcut to the game on the Windows desktop.", "desktop_shortcut"),
            ("Launch after install", "Offers to start the game when setup finishes. Silent installs skip this.", "launch_after_install"),
        ]
        for index, (title, description, key) in enumerate(options):
            check = M3Check(
                panel, title, self.bools[key], description=description,
                bg_color=COLORS.surface_container_low, hover_bg=COLORS.surface_container_high,
                font=self._font("title_small"), desc_font=self._font("body_small"),
                padx=14, pady=12, wraplength=320,
            )
            check.pack(fill="x")
            if index < len(options) - 1:
                tk.Frame(panel, bg=COLORS.outline_variant, height=1).pack(fill="x", padx=SPACE["lg"])

        notes = tk.Frame(page, bg=COLORS.surface)
        notes.pack(fill="x", pady=(16, 0))
        self._label(notes, "What setup does", "title_medium").pack(anchor="w")
        shortcuts_note = self._label(
            notes,
            "Setup installs to Program Files by default and asks for administrator rights. "
            "Players can pick another folder. Uninstalling removes the files from the game archive and keeps extra files. "
            "The license page appears only when you add a license file.",
            "body_medium", fg=COLORS.on_surface_variant, justify="left", anchor="w", wraplength=320,
        )
        self._fit_wrap(shortcuts_note)
        shortcuts_note.pack(fill="x", pady=(4, 0))

    # ------------------------------------------------------------------ page 4: build

    def _build_build_page(self, page: tk.Frame) -> None:
        summary = tk.Frame(page, bg=COLORS.surface_container_low)
        summary.pack(fill="x")
        for col in range(3):
            summary.columnconfigure(col, weight=1, uniform="summary")
        cells = [
            ("game", "Game", 0, 0, 1), ("version", "Version", 0, 1, 1), ("compression", "Compression", 0, 2, 1),
            ("installer", "Installer file", 1, 0, 1), ("music", "Music", 1, 1, 1), ("shortcuts", "Shortcuts", 1, 2, 1),
            ("branding", "Branding", 2, 0, 1), ("output", "Output folder", 2, 1, 2),
        ]
        self.summary_vars = {}
        for key, label, row, col, span in cells:
            cell = tk.Frame(summary, bg=COLORS.surface_container_low)
            cell.grid(row=row, column=col, columnspan=span, sticky="nw",
                      padx=(14 if col == 0 else 10, 8), pady=(10 if row == 0 else 3, 2 if row == 2 else 6))
            self._label(cell, label, "label_small", fg=COLORS.on_surface_variant,
                        bg=COLORS.surface_container_low).pack(anchor="w")
            var = tk.StringVar(value="")
            self.summary_vars[key] = var
            tk.Label(
                cell, textvariable=var, font=self._font("title_small"), fg=COLORS.on_surface,
                bg=COLORS.surface_container_low, justify="left", anchor="w",
                wraplength=220 if span == 1 else 460,
            ).pack(anchor="w", pady=(1, 0))

        tools = tk.Frame(page, bg=COLORS.surface)
        tools.pack(fill="x", pady=(12, 0))
        tools.columnconfigure(2, weight=1)
        self._label(tools, "Build tools", "title_medium").grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 2))
        self._label(tools, "Inno Setup", "label_large").grid(row=1, column=0, sticky="w", padx=(0, 8))
        self.iscc_mark = StatusMark(tools, size=18, state="neutral")
        self.iscc_mark.grid(row=1, column=1, sticky="w", padx=(0, 6), pady=(0, 2))
        self.iscc_status_lbl = self._fit_wrap(self._label(
            tools, "", "body_small", fg=COLORS.on_surface_variant, justify="left", anchor="w",
            wraplength=260, textvariable=self.iscc_status_var,
        ))
        self.iscc_status_lbl.grid(row=1, column=2, sticky="ew", pady=(0, 2))
        self.locate_btn = self._button(tools, "Locate ISCC.exe...", self._on_locate_iscc, kind="outlined", compact=True)
        self.locate_btn.grid(row=1, column=3, sticky="e", padx=(8, 0), pady=(0, 2))
        self._label(tools, "FreeArc", "label_large").grid(row=2, column=0, sticky="w", padx=(0, 8))
        self.arc_mark = StatusMark(tools, size=18, state="neutral")
        self.arc_mark.grid(row=2, column=1, sticky="w", padx=(0, 6))
        self.arc_status_lbl = self._fit_wrap(self._label(
            tools, "", "body_small", fg=COLORS.on_surface_variant, justify="left", anchor="w",
            wraplength=300, textvariable=self.arc_status_var,
        ))
        self.arc_status_lbl.grid(row=2, column=2, columnspan=2, sticky="ew")

        progress_head = tk.Frame(page, bg=COLORS.surface)
        progress_head.pack(fill="x", pady=(12, 0))
        self.stage_lbl = self._label(progress_head, "", "title_small", textvariable=self.stage_var)
        self.stage_lbl.pack(side="left")
        controls = tk.Frame(progress_head, bg=COLORS.surface)
        controls.pack(side="right")
        self.percent_lbl = self._label(controls, "", "label_large", fg=COLORS.primary,
                                       textvariable=self.percent_var, width=5, anchor="e")
        self.percent_lbl.pack(side="left")
        self.cancel_btn = self._button(controls, "Cancel build", self._cancel_build, kind="outlined", compact=True)

        self.progress = M3ProgressBar(page, height=10, bg_color=COLORS.surface)
        self.progress.pack(fill="x", pady=(4, 8))

        log_header = tk.Frame(page, bg=COLORS.surface)
        log_header.pack(fill="x", pady=(0, 4))
        self._label(log_header, "Build log", "label_medium", fg=COLORS.on_surface_variant).pack(side="left")
        self.save_log_btn = self._button(
            log_header, "Save log...", self._on_save_build_log, kind="text", compact=True,
        )
        self.save_log_btn.pack(side="right")

        log_frame = tk.Frame(page, bg=COLORS.surface_container_lowest, highlightthickness=1,
                             highlightbackground=COLORS.outline_variant, bd=0)
        log_frame.pack(fill="x")
        self.log_text = tk.Text(
            log_frame, width=1, height=5, wrap="word", state="disabled", bg=COLORS.surface_container_lowest,
            fg=COLORS.on_surface, font=(self.mono_family, 9), relief="flat", bd=0, padx=12, pady=8,
            insertbackground=COLORS.on_surface, selectbackground=COLORS.secondary_container,
            selectforeground=COLORS.on_secondary_container, highlightthickness=0,
        )
        self.log_text.pack(side="left", fill="both", expand=True)
        scrollbar = ttk.Scrollbar(log_frame, orient="vertical", command=self.log_text.yview,
                                  style="M3.Vertical.TScrollbar")
        scrollbar.pack(side="right", fill="y")
        self.log_text.configure(yscrollcommand=scrollbar.set)
        self.log_text.tag_configure("ok", foreground=COLORS.primary)
        self.log_text.tag_configure("err", foreground=COLORS.error)
        self.log_text.tag_configure("warn", foreground=COLORS.warning)
        self.log_text.tag_configure("muted", foreground=COLORS.on_surface_variant)
        self._clear_log()

        self._build_spacer = tk.Frame(page, bg=COLORS.surface)
        self._build_spacer.pack(fill="both", expand=True)

        self.result_frame = tk.Frame(page, bg=COLORS.primary_container)
        self.result_mark = StatusMark(self.result_frame, size=20, state="ok", bg_color=COLORS.primary_container)
        self.result_mark.pack(side="left", anchor="n", padx=(12, 0), pady=12)
        self.result_msg_lbl = tk.Label(
            self.result_frame, text="", font=self._font("body_medium"), fg=COLORS.on_primary_container,
            bg=COLORS.primary_container, justify="left", anchor="w", wraplength=320,
        )
        self._fit_wrap(self.result_msg_lbl)
        self.result_msg_lbl.pack(side="left", fill="x", expand=True, padx=(8, 12), pady=10)
        self.open_folder_btn = self._button(
            self.result_frame, "Open output folder", self._open_output_folder, kind="outlined",
            compact=True, parent_bg_color=COLORS.primary_container,
        )

    def _update_build_summary(self) -> None:
        if not self.summary_vars:
            return
        config = self._collect_config()
        art = []
        for label, value in (
            ("icon", config.icon_file), ("wizard art", config.wizard_image), ("logo", config.small_image),
        ):
            if not value:
                continue
            if label != "wizard art" and Path(value).suffix.lower() == ".exe":
                art.append(f"{label} from game exe")
            else:
                art.append(label)
        branding = ", ".join(art) if art else "Built-in art"
        branding += f", {config.brand_color}"
        if config.license_file:
            branding += ", license page"
        shortcuts: list[str] = []
        if config.start_menu_shortcut:
            shortcuts.append("Start Menu")
        if config.desktop_shortcut:
            shortcuts.append("Desktop")
        if config.launch_after_install:
            shortcuts.append("Launch after install")
        self.summary_vars["game"].set(config.display_name)
        self.summary_vars["version"].set(config.version or "(not set)")
        self.summary_vars["compression"].set(f"{config.compression.title}, {config.compression.badge}")
        self.summary_vars["music"].set(Path(config.music_file).name if config.music_file else "None")
        self.summary_vars["installer"].set(config.installer_filename)
        self.summary_vars["shortcuts"].set(", ".join(shortcuts) if shortcuts else "None")
        self.summary_vars["branding"].set(branding)
        self.summary_vars["output"].set(config.output_dir or "(not set)")

    def _refresh_tools_status(self) -> None:
        if not hasattr(self, "iscc_status_lbl"):
            return
        preferred = self.vars["iscc_path"].get().strip()
        iscc = find_iscc(preferred)
        if iscc is not None:
            bundled_iscc = find_bundled_iscc()
            try:
                using_bundled = bundled_iscc is not None and Path(iscc).resolve() == bundled_iscc.resolve()
            except OSError:
                using_bundled = False
            if using_bundled:
                self.iscc_status_var.set("Bundled Inno Setup is ready. Use Locate ISCC.exe to pick a newer copy.")
                self.sidebar_iscc_var.set("Inno Setup bundled")
            else:
                self.iscc_status_var.set(f"Ready: {iscc}")
                self.sidebar_iscc_var.set("Inno Setup ready")
            self.iscc_status_lbl.configure(fg=COLORS.on_surface_variant)
            self.iscc_mark.set_state("ok")
            self._rail_marks["iscc"].set_state("ok")
            self._rail_status_labels["iscc"].configure(fg=COLORS.on_surface_variant)
        elif preferred:
            self.iscc_status_var.set(f"Not found at the selected path: {preferred}. Select ISCC.exe again.")
            self.iscc_status_lbl.configure(fg=COLORS.error)
            self.iscc_mark.set_state("error")
            self._rail_marks["iscc"].set_state("error")
            self.sidebar_iscc_var.set("Inno Setup path invalid")
            self._rail_status_labels["iscc"].configure(fg=COLORS.error)
        else:
            self.iscc_status_var.set("Inno Setup compiler is missing. Restore vendor/inno, or select ISCC.exe.")
            self.iscc_status_lbl.configure(fg=COLORS.error)
            self.iscc_mark.set_state("error")
            self._rail_marks["iscc"].set_state("error")
            self.sidebar_iscc_var.set("Inno Setup missing")
            self._rail_status_labels["iscc"].configure(fg=COLORS.error)

        bundled = find_bundled_tools()
        if bundled is not None:
            self.arc_status_var.set(f"FreeArc {bundled.arc_version} and the unpacker library are bundled. No extra downloads.")
            self.arc_status_lbl.configure(fg=COLORS.on_surface_variant)
            self.arc_mark.set_state("ok")
            self._rail_marks["arc"].set_state("ok")
            self.sidebar_arc_var.set(f"FreeArc {bundled.arc_version} bundled")
            self._rail_status_labels["arc"].configure(fg=COLORS.on_surface_variant)
        else:
            self.arc_status_var.set("FreeArc files are missing. Restore the vendor/freearc folder.")
            self.arc_status_lbl.configure(fg=COLORS.error)
            self.arc_mark.set_state("error")
            self._rail_marks["arc"].set_state("error")
            self.sidebar_arc_var.set("FreeArc files missing")
            self._rail_status_labels["arc"].configure(fg=COLORS.error)

    def _on_locate_iscc(self) -> None:
        current = self.vars["iscc_path"].get().strip()
        initial = ""
        if current:
            parent = Path(current).expanduser().parent
            if parent.is_dir():
                initial = str(parent)
        if not initial:
            initial = str(Path.home())
        chosen = filedialog.askopenfilename(
            parent=self.root, title="Locate ISCC.exe", initialdir=initial,
            filetypes=[("Inno Setup compiler", "ISCC.exe"), ("Programs", "*.exe"), ("All files", "*.*")],
        )
        if not chosen:
            return
        if Path(chosen).name.lower() != "iscc.exe":
            if not messagebox.askyesno(
                "Is this the Inno Setup compiler?",
                "The selected file is not named ISCC.exe. Use it anyway?",
                parent=self.root,
            ):
                return
        self.vars["iscc_path"].set(chosen)
        self._refresh_tools_status()

    # ------------------------------------------------------------------ form state

    def _collect_config(self) -> InstallerConfig:
        data: dict[str, object] = {key: var.get().strip() for key, var in self.vars.items()}
        data["compression"] = CompressionLevel(str(data["compression"]))
        data["music_v_level"] = self._selected_music_level()
        volume = self._volume_value()
        data["music_volume"] = max(0, min(100, int(round(volume)))) if volume is not None else 40
        for key, var in self.bools.items():
            data[key] = bool(var.get())
        return InstallerConfig(**data)  # type: ignore[arg-type]

    def _apply_config(self, config: InstallerConfig) -> None:
        self._stop_sample_playback()
        data = config.to_dict()
        self._loading = True
        try:
            for key, var in self.vars.items():
                value = data.get(key, "")
                var.set("" if value is None else str(value))
            for key, var in self.bools.items():
                var.set(bool(data.get(key, False)))
            self.volume_var.set(float(data.get("music_volume", 40)))
            try:
                level = max(0, min(MP3_LEVEL_COUNT - 1, int(data.get("music_v_level", DEFAULT_MP3_LEVEL))))
            except (TypeError, ValueError):
                level = DEFAULT_MP3_LEVEL
            self.music_level_var.set(_music_level_label(level))
        finally:
            self._loading = False
        self._folder_touched = bool(config.install_folder.strip())
        self._installer_touched = bool(config.installer_name.strip())
        self.volume_label_var.set(f"{int(round(float(self.volume_var.get())))}%")
        self._refresh_after_config()

    def _refresh_after_config(self) -> None:
        self.installer_preview_text()
        self._refresh_level_cards()
        self._refresh_color_widgets()
        self._update_music_level_help()
        self._update_music_summary()
        self._refresh_preview()
        self._refresh_tools_status()
        self._update_build_summary()
        self._update_title()

    def _update_title(self) -> None:
        if self.project_path is not None:
            self.root.title(f"{APP_NAME} - {self.project_path.name}")
        else:
            self.root.title(f"{APP_NAME} - Installer Maker")

    def installer_preview_text(self) -> None:
        config = self._collect_config()
        output = config.output_dir
        if output:
            self.installer_preview_var.set(str(Path(output).expanduser() / config.installer_filename))
        else:
            self.installer_preview_var.set(f"{config.installer_filename}  (choose an output folder)")

    def _on_title_changed(self, *_args) -> None:
        if self._loading:
            return
        base = _derive_folder_name(self.vars["game_name"].get())
        if not self._folder_touched:
            self.vars["install_folder"].set(base)
        if not self._installer_touched:
            self.vars["installer_name"].set(f"{base}-Setup" if base else "")

    def _bind_traces(self) -> None:
        self.vars["game_name"].trace_add("write", self._on_title_changed)
        for key in ("installer_name", "output_dir", "game_name", "install_folder"):
            self.vars[key].trace_add("write", lambda *_a: self._loading or self.installer_preview_text())
        for key in ("brand_color",):
            self.vars[key].trace_add("write", lambda *_a: self._loading or self._refresh_color_widgets())
            self.vars[key].trace_add("write", self._schedule_preview)
        for key in ("wizard_image", "small_image", "icon_file", "game_name", "version", "music_file",
                    "welcome_title", "welcome_text"):
            self.vars[key].trace_add("write", self._schedule_preview)
        self.vars["music_file"].trace_add("write", self._on_music_file_changed)
        self.music_level_var.trace_add("write", self._on_music_level_changed)
        self.bools["music_autostart"].trace_add("write", self._schedule_preview)
        for key in ("music_loop", "music_autostart"):
            self.bools[key].trace_add("write", lambda *_a: self._loading or self._update_music_summary())
        self.volume_var.trace_add("write", lambda *_a: self._loading or self._update_music_summary())

    # ------------------------------------------------------------------ navigation

    def _show_step(self, index: int) -> None:
        if index != 2:
            self._stop_sample_playback()
        self.current = index
        for page in self.pages:
            page.pack_forget()
        self.pages[index].pack(fill="both", expand=True)
        self.content.reset_scroll()
        heading, subheading = STEP_HEADINGS[index]
        self.step_lbl.configure(text=f"Step {index + 1} of {len(STEP_NAMES)}")
        self.heading_lbl.configure(text=heading)
        self.subheading_lbl.configure(text=subheading)
        self._refresh_rail()
        if index == 0:
            self.installer_preview_text()
        if index == 2:
            self._refresh_color_widgets()
            self._update_music_summary()
            self._schedule_preview()
        if index == 4:
            self._update_build_summary()
            self._refresh_tools_status()
        self._update_nav()

    def _update_nav(self) -> None:
        if self.building:
            self._set_enabled(self.back_btn, False)
            self._set_enabled(self.open_btn, False)
            self._set_enabled(self.save_btn, False)
            self._set_enabled(self.locate_btn, False)
            self.next_btn.set_text("Building...")
            self._set_enabled(self.next_btn, False)
            return
        self._set_enabled(self.back_btn, self.current > 0)
        self._set_enabled(self.open_btn, True)
        self._set_enabled(self.save_btn, True)
        self._set_enabled(self.locate_btn, True)
        if self.current == 4:
            self.next_btn.set_text("Build again" if self.build_state == "done" else "Build installer")
        else:
            self.next_btn.set_text("Next")
        self._set_enabled(self.next_btn, True)

    def _validate_step(self, index: int) -> bool:
        config = self._collect_config()
        errors: list[str] = []
        if index == 0:
            errors = config.validate_game()
        elif index == 2:
            errors = config.validate_branding()
            if not errors:
                for label, value in (
                    ("Icon", config.icon_file), ("Wizard image", config.wizard_image), ("Small image", config.small_image),
                ):
                    if value:
                        try:
                            check_image_file(value)
                        except AssetError as exc:
                            errors.append(f"{label}: {exc}")
        if errors:
            messagebox.showwarning("Check this step", "\n".join(errors), parent=self.root)
            return False
        return True

    def _next(self) -> None:
        if self.building:
            return
        if self.current < len(STEP_NAMES) - 1:
            if self._validate_step(self.current):
                self._show_step(self.current + 1)
        else:
            self._start_build()

    def _back(self) -> None:
        if not self.building and self.current > 0:
            self._show_step(self.current - 1)

    def _on_step_click(self, target: int) -> None:
        if self.building or target == self.current:
            return
        if target > self.current:
            for step in range(self.current, target):
                if not self._validate_step(step):
                    if step != self.current:
                        self._show_step(step)
                    return
        self._show_step(target)

    # ------------------------------------------------------------------ project files

    def _on_open_project(self) -> None:
        if self.building:
            return
        chosen = filedialog.askopenfilename(
            parent=self.root, title="Open a PackIt project",
            initialdir=str(self.project_path.parent) if self.project_path else str(Path.home()),
            filetypes=[("PackIt project", "*.packit.json *.json"), ("All files", "*.*")],
        )
        if not chosen:
            return
        try:
            data = json.loads(Path(chosen).read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("The project file does not contain a settings object.")
            if isinstance(data.get("settings"), dict):
                data = data["settings"]
            config = InstallerConfig.from_dict(data)
        except (OSError, ValueError, TypeError) as exc:
            messagebox.showerror("Could not open project", f"The project file could not be read.\n\n{exc}", parent=self.root)
            return
        self.project_path = Path(chosen)
        self.build_result = None
        self.build_state = "idle"
        self.result_frame.pack_forget()
        self._clear_log()
        self.progress.set(0.0)
        self.percent_var.set("0%")
        self.stage_var.set("Ready to build.")
        self._apply_config(config)
        self._show_step(0)

    def _on_save_project(self) -> None:
        if self.building:
            return
        if self.project_path is not None:
            target = self.project_path
        else:
            chosen = filedialog.asksaveasfilename(
                parent=self.root, title="Save PackIt project", initialdir=str(Path.home()),
                initialfile="my-game.packit.json", defaultextension=".packit.json",
                filetypes=[("PackIt project", "*.packit.json"), ("JSON", "*.json")],
            )
            if not chosen:
                return
            target = Path(chosen)
        config = self._collect_config()
        payload = {"packit_project": 1, "settings": config.to_dict()}
        try:
            target.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        except OSError as exc:
            messagebox.showerror("Could not save project", f"The project could not be saved.\n\n{exc}", parent=self.root)
            return
        self.project_path = target
        self._update_title()
        self._append_log(f"Project saved: {target}", "ok")

    # ------------------------------------------------------------------ build

    def _clear_log(self) -> None:
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.insert("end", "No build output yet.\n", ("muted",))
        self.log_text.configure(state="disabled")

    def _on_save_build_log(self) -> None:
        initial_dir = str(Path.home())
        try:
            output_dir = Path(self.vars["output_dir"].get().strip()).expanduser()
            if output_dir.is_dir():
                initial_dir = str(output_dir)
        except (OSError, KeyError):
            pass
        chosen = filedialog.asksaveasfilename(
            parent=self.root, title="Save build log", initialdir=initial_dir,
            initialfile="packit-build.log", defaultextension=".log",
            filetypes=[("Log files", "*.log"), ("Text files", "*.txt"), ("All files", "*.*")],
        )
        if not chosen:
            return
        target = Path(chosen)
        text = self.log_text.get("1.0", "end-1c")
        if not text.endswith("\n"):
            text += "\n"
        try:
            target.write_text(text, encoding="utf-8")
        except OSError as exc:
            messagebox.showerror(
                "Could not save build log", f"The build log could not be saved.\n\n{exc}", parent=self.root,
            )
            return
        self._append_log(f"Build log saved: {target}", "ok")

    def _append_log(self, text: str, tag: str | None = None) -> None:
        if not hasattr(self, "log_text"):
            return
        self.log_text.configure(state="normal")
        for line in str(text).splitlines() or [""]:
            self.log_text.insert("end", line + "\n", (tag,) if tag else ())
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def _set_progress(self, percent: float | None) -> None:
        if percent is None:
            return
        value = max(0.0, min(100.0, float(percent)))
        self.progress.set(value)
        self.percent_var.set(f"{int(round(value))}%")

    def _start_build(self) -> None:
        if self.building:
            return
        config = self._collect_config()
        errors = config.validate()
        if errors:
            messagebox.showwarning("Check the project", "\n".join(errors), parent=self.root)
            return
        self.building = True
        self.build_state = "building"
        self.build_result = None
        self.closing = False
        self.cancel_event = threading.Event()
        self.result_frame.pack_forget()
        self._clear_log()
        self._append_log("Starting build...", "muted")
        self._set_progress(0.0)
        self.stage_var.set("Checking project...")
        self.cancel_btn.set_text("Cancel build")
        self._set_enabled(self.cancel_btn, True)
        self.cancel_btn.pack(side="left", padx=(10, 0))
        self._update_nav()
        self._refresh_tools_status()
        worker = threading.Thread(target=self._build_worker, args=(config,), daemon=True, name="packit-build")
        worker.start()

    def _build_worker(self, config: InstallerConfig) -> None:
        try:
            build_installer(config, on_event=self.queue.put, cancel_event=self.cancel_event)
        except BuildCancelled as exc:
            self.queue.put(BuildEvent("cancelled", str(exc) or "Build cancelled."))
        except BuildError as exc:
            self.queue.put(BuildEvent("error", str(exc)))
        except Exception as exc:  # Keep the GUI alive even for unexpected failures.
            self.queue.put(BuildEvent("error", f"Unexpected error: {exc}"))

    def _cancel_build(self) -> None:
        if self.building and self.cancel_event is not None:
            self.cancel_event.set()
            self._set_enabled(self.cancel_btn, False)
            self.cancel_btn.set_text("Cancelling...")
            self.stage_var.set("Cancelling build...")
            self._append_log("Cancelling build...", "muted")

    def _poll_build_queue(self) -> None:
        if self.destroyed:
            return
        try:
            while True:
                event = self.queue.get_nowait()
                self._handle_build_event(event)
                if self.destroyed:
                    return
        except queue.Empty:
            pass
        if not self.destroyed:
            self._poll_id = self.root.after(60, self._poll_build_queue)

    def _handle_build_event(self, event: BuildEvent) -> None:
        if event.kind == "log":
            self._append_log(event.message)
        elif event.kind == "stage":
            if event.message:
                self.stage_var.set(event.message)
            self._set_progress(event.percent)
        elif event.kind == "progress":
            self._set_progress(event.percent)
        elif event.kind == "done" and event.result is not None:
            self._finish_success(event.result)
        elif event.kind == "cancelled":
            self._finish_failure(event.message or "Build cancelled.", cancelled=True)
        elif event.kind == "error":
            self._finish_failure(event.message or "The build failed.", cancelled=False)

    def _hide_cancel(self) -> None:
        self.cancel_btn.pack_forget()

    def _finish_success(self, result: BuildResult) -> None:
        self.building = False
        self.build_state = "done"
        self.build_result = result
        self._hide_cancel()
        self.progress.set(100.0)
        self.percent_var.set("100%")
        self.stage_var.set("Build complete.")
        if self.closing:
            self._destroy_now()
            return
        message = (
            f"Installer ready. {format_bytes(result.installer_bytes)}, "
            f"archive {result.archive_percent:.1f}% of the game, {result.duration_seconds:.1f} s\n"
            f"{result.installer_path}"
        )
        self._show_result(message, ok=True)
        self._update_nav()

    def _finish_failure(self, message: str, cancelled: bool) -> None:
        self.building = False
        self.build_state = "cancelled" if cancelled else "error"
        self._hide_cancel()
        if cancelled:
            self.stage_var.set("Build cancelled. Temporary files were removed.")
            self._append_log("Build cancelled.", "muted")
        else:
            self.stage_var.set("Build failed.")
            self._append_log(message, "err")
        if self.closing:
            self._destroy_now()
            return
        text = message if not cancelled else "Build cancelled. The game folder was not changed and temporary files were removed."
        self._show_result(text, ok=False)
        self._update_nav()

    def _show_result(self, message: str, ok: bool) -> None:
        if ok:
            bg, fg = COLORS.primary_container, COLORS.on_primary_container
        else:
            bg, fg = COLORS.error_container, COLORS.on_error_container
        self.result_frame.configure(bg=bg)
        self.result_mark.configure(bg=bg)
        self.result_mark.set_state("ok" if ok else "error")
        self.result_msg_lbl.configure(text=message, bg=bg, fg=fg)
        self.open_folder_btn.pack_forget()
        if ok:
            self.open_folder_btn.pack(side="right", padx=(8, 12), pady=8)
        self.result_frame.pack(fill="x", pady=(10, 0), before=self._build_spacer)

    def _open_output_folder(self) -> None:
        folder = self.build_result.installer_path.parent if self.build_result else None
        if folder is None or not folder.exists():
            messagebox.showinfo("Output folder", "Build the installer first. The output folder is created during the build.", parent=self.root)
            return
        try:
            if os.name == "nt":
                os.startfile(str(folder))  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(folder)])
            else:
                subprocess.Popen(["xdg-open", str(folder)])
        except OSError as exc:
            messagebox.showwarning("Could not open folder", f"Open this folder yourself:\n{folder}\n\n{exc}", parent=self.root)

    # ------------------------------------------------------------------ about

    def _open_about(self) -> None:
        existing = self.about_window
        if existing is not None:
            try:
                if existing.winfo_exists():
                    existing.lift()
                    try:
                        existing.grab_set()
                    except tk.TclError:
                        pass
                    self.about_close_btn.focus_set()
                    return
            except tk.TclError:
                pass
        window = tk.Toplevel(self.root)
        window.title("About PackIt!")
        window.configure(bg=COLORS.surface_container_high)
        window.resizable(False, False)
        window.transient(self.root)
        window.protocol("WM_DELETE_WINDOW", self._close_about)
        window.bind("<Escape>", lambda _e: self._close_about())
        window.bind("<Tab>", lambda _e: self._cycle_about_focus(False))
        window.bind("<Shift-Tab>", lambda _e: self._cycle_about_focus(True))
        window.bind("<ISO_Left_Tab>", lambda _e: self._cycle_about_focus(True))
        self.about_window = window
        self.update_result = None
        self._about_poll_id = None
        self._about_update_queue = None

        body = tk.Frame(window, bg=COLORS.surface_container_high)
        body.pack(fill="both", expand=True, padx=SPACE["xl"], pady=SPACE["xl"])

        header = tk.Frame(body, bg=COLORS.surface_container_high)
        header.pack(fill="x")
        primary_rgb = tuple(int(COLORS.primary[i:i + 2], 16) for i in (1, 3, 5))
        try:
            icon = make_default_icon(primary_rgb).resize((56, 56), Image.LANCZOS)
            self._about_icon_photo = ImageTk.PhotoImage(icon)
            tk.Label(header, image=self._about_icon_photo, bg=COLORS.surface_container_high, bd=0).pack(side="left")
        except Exception:
            self._about_icon_photo = None
        titles = tk.Frame(header, bg=COLORS.surface_container_high)
        titles.pack(side="left", padx=(SPACE["lg"], 0), fill="x", expand=True)
        self.about_title_lbl = self._label(titles, "PackIt!", "headline", anchor="w")
        self.about_title_lbl.pack(anchor="w")
        self.about_version_lbl = self._label(titles, f"Version {__version__}", "body_medium",
                                             fg=COLORS.on_surface_variant, anchor="w")
        self.about_version_lbl.pack(anchor="w", pady=(1, 0))

        self._label(
            body,
            "PackIt repacks your game files and builds a Windows installer with the bundled FreeArc and Inno Setup.",
            "body_medium", fg=COLORS.on_surface_variant, justify="left", anchor="w", wraplength=430,
        ).pack(fill="x", pady=(SPACE["lg"], SPACE["md"]))

        info = tk.Frame(body, bg=COLORS.surface_container_high)
        info.pack(fill="x")
        info_rows = (
            ("Purpose", "Personal game repacking and Windows installer builds."),
            ("Bundled tools", "FreeArc and the Inno Setup compiler are included."),
            ("License", "GPLv3. The generated installer is not code signed."),
            ("Use", "Only repack game files you own or have permission to distribute."),
        )
        for index, (title, value) in enumerate(info_rows):
            if index > 0:
                tk.Frame(info, bg=COLORS.outline_variant, height=1).pack(fill="x")
            row = tk.Frame(info, bg=COLORS.surface_container_high)
            row.pack(fill="x", pady=SPACE["sm"])
            self._label(row, title, "label_small", fg=COLORS.on_surface_variant,
                        bg=COLORS.surface_container_high, width=13, anchor="nw").pack(side="left", anchor="n")
            self._label(row, value, "body_small", bg=COLORS.surface_container_high,
                        justify="left", anchor="w", wraplength=330).pack(side="left", fill="x", expand=True)

        self._label(body, "Updates", "title_medium").pack(anchor="w", pady=(SPACE["md"], 2))
        self.update_status_var = tk.StringVar(value="Not checked yet.")
        self.update_status_lbl = self._label(
            body, "", "body_small", fg=COLORS.on_surface_variant,
            textvariable=self.update_status_var, justify="left", anchor="w", wraplength=430,
        )
        self.update_status_lbl.pack(fill="x")
        update_row = tk.Frame(body, bg=COLORS.surface_container_high)
        update_row.pack(fill="x", pady=(SPACE["sm"], 0))
        self.update_check_btn = self._button(
            update_row, "Check for updates", self._start_update_check, kind="outlined", compact=True,
        )
        self.update_check_btn.pack(side="left")
        self.update_open_btn = self._button(
            update_row, "Open download page", self._open_update_page, kind="filled", compact=True,
        )

        footer = tk.Frame(body, bg=COLORS.surface_container_high)
        footer.pack(fill="x", pady=(SPACE["lg"], 0))
        self.about_close_btn = self._button(footer, "Close", self._close_about, kind="text")
        self.about_close_btn.pack(side="right")

        self._fit_about_window(center=True)
        window.after_idle(self._grab_about)
        self._start_update_check()

    def _fit_about_window(self, *, center: bool) -> None:
        window = self.about_window
        if window is None:
            return
        try:
            if not window.winfo_exists():
                return
            window.update_idletasks()
        except tk.TclError:
            return
        width = max(480, window.winfo_reqwidth())
        height = max(420, window.winfo_reqheight()) + 16
        if center:
            x = self.root.winfo_rootx() + max(0, (self.root.winfo_width() - width) // 2)
            y = self.root.winfo_rooty() + max(0, (self.root.winfo_height() - height) // 2)
        else:
            x, y = window.winfo_x(), window.winfo_y()
        window.geometry(f"{width}x{height}+{x}+{y}")

    def _grab_about(self) -> None:
        window = self.about_window
        if window is None:
            return
        try:
            if not window.winfo_exists():
                return
            window.grab_set()
            self.about_close_btn.focus_set()
        except tk.TclError:
            pass

    def _cycle_about_focus(self, backwards: bool) -> str:
        window = self.about_window
        if window is None:
            return "break"
        controls = [self.update_check_btn]
        if self.update_open_btn.winfo_manager():
            controls.append(self.update_open_btn)
        controls.append(self.about_close_btn)
        try:
            current = window.focus_get()
        except (tk.TclError, KeyError):
            current = None
        if current in controls:
            index = controls.index(current)
            target = controls[(index + (-1 if backwards else 1)) % len(controls)]
        else:
            target = controls[-1] if backwards else controls[0]
        target.focus_set()
        return "break"

    def _close_about(self) -> None:
        window = self.about_window
        if window is None:
            return
        poll_id = self._about_poll_id
        self._about_poll_id = None
        self._about_update_queue = None
        self.update_result = None
        if poll_id is not None:
            try:
                window.after_cancel(poll_id)
            except tk.TclError:
                pass
        self.about_window = None
        try:
            window.destroy()
        except tk.TclError:
            pass
        if not self.destroyed:
            try:
                self.about_btn.focus_set()
            except tk.TclError:
                pass

    def _start_update_check(self) -> None:
        window = self.about_window
        if window is None or not hasattr(self, "update_check_btn"):
            return
        try:
            if not window.winfo_exists():
                return
        except tk.TclError:
            return
        if self._about_poll_id is not None:
            try:
                window.after_cancel(self._about_poll_id)
            except tk.TclError:
                pass
            self._about_poll_id = None
        results: queue.Queue[tuple[str, object]] = queue.Queue()
        self._about_update_queue = results
        self.update_result = None
        self.update_open_btn.pack_forget()
        self.update_check_btn.set_text("Checking...")
        self._set_enabled(self.update_check_btn, False)
        self.update_status_var.set("Checking for updates...")

        def worker() -> None:
            try:
                results.put(("ok", check_for_update(__version__)))
            except UpdateCheckError as exc:
                results.put(("error", str(exc)))
            except Exception:
                results.put(("error", "Try again later."))

        threading.Thread(target=worker, daemon=True, name="packit-update-check").start()
        self._about_poll_id = window.after(100, self._poll_about_updates)

    def _poll_about_updates(self) -> None:
        self._about_poll_id = None
        window = self.about_window
        results = self._about_update_queue
        if window is None or results is None:
            return
        try:
            if not window.winfo_exists():
                return
        except tk.TclError:
            return
        try:
            kind, payload = results.get_nowait()
        except queue.Empty:
            self._about_poll_id = window.after(100, self._poll_about_updates)
            return
        self._about_update_queue = None
        self._finish_update_check(kind, payload)

    def _finish_update_check(self, kind: str, payload: object) -> None:
        window = self.about_window
        if window is None:
            return
        try:
            if not window.winfo_exists():
                return
        except tk.TclError:
            return
        self.update_check_btn.set_text("Check again")
        self._set_enabled(self.update_check_btn, True)
        if kind == "ok" and isinstance(payload, UpdateInfo):
            self.update_result = payload
            if payload.update_available:
                self.update_status_var.set(
                    f"Version {payload.latest_version} is available. You have {payload.current_version}."
                )
                if payload.release_url:
                    self.update_open_btn.pack(side="left", padx=(SPACE["sm"], 0))
                else:
                    self.update_open_btn.pack_forget()
            else:
                self.update_status_var.set(f"You have the latest version ({payload.current_version}).")
                self.update_open_btn.pack_forget()
            self._fit_about_window(center=False)
        else:
            self.update_result = None
            detail = str(payload).strip()
            self.update_status_var.set(
                f"Could not check for updates. {detail}" if detail else "Could not check for updates."
            )
            self.update_open_btn.pack_forget()
            self._fit_about_window(center=False)

    def _open_update_page(self) -> None:
        result = self.update_result
        if result is None or not result.release_url:
            return
        self._open_url(result.release_url)

    def _open_url(self, url: str) -> None:
        try:
            webbrowser.open(url)
        except Exception as exc:
            messagebox.showwarning(
                "Could not open page",
                f"Open this page yourself:\n{url}\n\n{exc}",
                parent=self.root,
            )

    # ------------------------------------------------------------------ startup updates

    def _start_startup_update_check(self) -> None:
        if self.destroyed:
            return
        results: queue.Queue[tuple[str, object]] = queue.Queue()
        self._startup_update_queue = results

        def worker() -> None:
            try:
                results.put(("ok", check_for_update(__version__)))
            except UpdateCheckError:
                results.put(("error", None))
            except Exception:
                results.put(("error", None))

        threading.Thread(
            target=worker, daemon=True, name="packit-startup-update-check",
        ).start()
        self._startup_poll_id = self.root.after(150, self._poll_startup_updates)

    def _poll_startup_updates(self) -> None:
        self._startup_poll_id = None
        results = self._startup_update_queue
        if self.destroyed or results is None:
            return
        try:
            kind, payload = results.get_nowait()
        except queue.Empty:
            self._startup_poll_id = self.root.after(150, self._poll_startup_updates)
            return
        self._startup_update_queue = None
        if kind == "ok" and isinstance(payload, UpdateInfo) and payload.update_available:
            self._show_startup_update_notice(payload)

    def _show_startup_update_notice(self, info: UpdateInfo) -> None:
        if self.destroyed or not info.update_available:
            return
        self.startup_update_result = info
        self.update_notice_var.set(
            f"PackIt {info.latest_version} is available. You have {info.current_version}."
        )
        if info.release_url:
            self.update_notice_open_btn.pack(side="right", padx=(SPACE["sm"], 0))
        else:
            self.update_notice_open_btn.pack_forget()
        if not self.update_notice.winfo_manager():
            self.update_notice.pack(
                side="top", fill="x", padx=SPACE["xxl"], pady=(0, SPACE["sm"]),
                before=self.content,
            )

    def _dismiss_update_notice(self) -> None:
        self.update_notice.pack_forget()
        self.startup_update_result = None
        self.update_notice_var.set("")

    def _open_startup_update_page(self) -> None:
        result = self.startup_update_result
        if result is None or not result.release_url:
            return
        self._open_url(result.release_url)

    # ------------------------------------------------------------------ close

    def _destroy_now(self) -> None:
        if self.destroyed:
            return
        self._stop_sample_playback()
        self.destroyed = True
        if self.about_window is not None:
            try:
                self._close_about()
            except tk.TclError:
                pass
        self._startup_update_queue = None
        for after_id in (
            self._poll_id, self._preview_after_id, self._about_poll_id, self._startup_poll_id,
        ):
            if after_id is not None:
                try:
                    self.root.after_cancel(after_id)
                except tk.TclError:
                    pass
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def _on_close(self) -> None:
        if not self.building:
            self._destroy_now()
            return
        if not messagebox.askyesno(
            "Build in progress",
            "A build is still running.\n\nCancel the build, remove temporary files and exit?",
            parent=self.root,
        ):
            return
        self.closing = True
        if self.cancel_event is not None:
            self.cancel_event.set()
        self._set_enabled(self.cancel_btn, False)
        self.cancel_btn.set_text("Cancelling...")
        self.stage_var.set("Cancelling build before exit...")
        self._append_log("Cancelling build and removing temporary files...", "muted")


def run() -> None:
    """Start the PackIt GUI."""
    root = tk.Tk()
    WizardApp(root)
    root.mainloop()


if __name__ == "__main__":
    run()
