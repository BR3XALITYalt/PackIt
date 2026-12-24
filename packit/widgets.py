"""Material Design 3 styled Tk controls used by the PackIt wizard.

Tk has no built-in Material widgets, so buttons, fields, selection controls,
switches and progress are drawn on canvases. Every interactive control takes
keyboard focus, shows a visible focus indicator and exposes its state through
attributes used by the tests.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk
from typing import Callable

from .theme import COLORS, blend


def parent_bg(widget: tk.Misc, default: str | None = None) -> str:
    try:
        value = widget.cget("bg")
        return str(value) if value else (default or COLORS.surface)
    except tk.TclError:
        return default or COLORS.surface


def round_rect(canvas: tk.Canvas, x1: float, y1: float, x2: float, y2: float,
               radius: float, **kwargs) -> int:
    """Draw a rounded rectangle as a smoothed polygon."""
    radius = max(0.0, min(radius, (x2 - x1) / 2, (y2 - y1) / 2))
    if radius <= 0:
        return canvas.create_rectangle(x1, y1, x2, y2, **kwargs)
    points = [
        x1 + radius, y1, x2 - radius, y1, x2, y1, x2, y1 + radius,
        x2, y2 - radius, x2, y2, x2 - radius, y2, x1 + radius, y2,
        x1, y2, x1, y2 - radius, x1, y1 + radius, x1, y1,
    ]
    return canvas.create_polygon(points, smooth=True, splinesteps=24, **kwargs)


class ScrollableFrame(tk.Frame):
    """Vertical scroll area whose inner frame keeps the full width."""

    def __init__(self, parent: tk.Misc, *, bg: str | None = None) -> None:
        self._bg = bg or parent_bg(parent)
        super().__init__(parent, bg=self._bg)
        self.canvas = tk.Canvas(self, bg=self._bg, highlightthickness=0, bd=0, yscrollincrement=20)
        self.scrollbar = ttk.Scrollbar(
            self, orient="vertical", command=self.canvas.yview, style="M3.Vertical.TScrollbar",
        )
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner = tk.Frame(self.canvas, bg=self._bg)
        self._window = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self._scrollbar_visible = False
        self.inner.bind("<Configure>", self._on_inner_configure)
        self.canvas.bind("<Configure>", self._on_canvas_configure)

    def _on_inner_configure(self, _event: tk.Event | None = None) -> None:
        box = self.canvas.bbox("all")
        if box is None:
            box = (0, 0, self.canvas.winfo_width(), self.inner.winfo_reqheight())
        self.canvas.configure(scrollregion=box)
        self._sync_scrollbar()

    def _on_canvas_configure(self, event: tk.Event) -> None:
        self.canvas.itemconfigure(self._window, width=event.width)
        self._sync_scrollbar()

    def _sync_scrollbar(self) -> None:
        needed = self.inner.winfo_reqheight() > self.canvas.winfo_height() + 1
        if needed and not self._scrollbar_visible:
            self.scrollbar.pack(side="right", fill="y")
            self._scrollbar_visible = True
        elif not needed and self._scrollbar_visible:
            self.scrollbar.pack_forget()
            self._scrollbar_visible = False
            self.canvas.yview_moveto(0.0)

    def reset_scroll(self) -> None:
        self.canvas.yview_moveto(0.0)
        self.after_idle(self._sync_scrollbar)

    def bind_wheel(self) -> None:
        """Bind the mouse wheel on all current children so the page scrolls."""
        def walk(widget: tk.Misc) -> None:
            if isinstance(widget, (tk.Text, tk.Listbox)):
                return
            widget.bind("<MouseWheel>", self._on_mousewheel, add="+")
            widget.bind("<Button-4>", self._on_mousewheel, add="+")
            widget.bind("<Button-5>", self._on_mousewheel, add="+")
            for child in widget.winfo_children():
                walk(child)

        walk(self.inner)

    def _on_mousewheel(self, event: tk.Event) -> str | None:
        if self.inner.winfo_reqheight() <= self.canvas.winfo_height() + 1:
            return None
        if getattr(event, "num", None) == 4:
            step = -1
        elif getattr(event, "num", None) == 5:
            step = 1
        else:
            step = -1 if event.delta > 0 else 1
        self.canvas.yview_scroll(step, "units")
        return "break"


class M3Button(tk.Canvas):
    """Filled, tonal, outlined or text button with a pill shape."""

    def __init__(self, parent: tk.Misc, text: str, command: Callable[[], None], *,
                 kind: str = "filled", compact: bool = False,
                 parent_bg_color: str | None = None,
                 font: tuple[str, int, str] | None = None) -> None:
        self._kind = kind
        self._compact = compact
        self._parent_bg = parent_bg_color or parent_bg(parent)
        self._font = font or ("DejaVu Sans", 10, "bold")
        self._command = command
        self._enabled = True
        self._hover = False
        self._pressed = False
        self._focused = False
        self._fixed_width: int | None = None
        self.text = text
        self._pad_x = 14 if compact else 24
        height = 40 if compact else 48
        self._measure_font = tkfont.Font(root=parent.winfo_toplevel(), font=self._font)
        width = self._measure_font.measure(text) + self._pad_x * 2 + 8
        super().__init__(parent, width=max(width, 64), height=height, bg=self._parent_bg,
                         highlightthickness=0, bd=0, takefocus=1, cursor="hand2")
        self.bind("<Configure>", lambda _e: self._draw())
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<FocusIn>", self._on_focus_in)
        self.bind("<FocusOut>", self._on_focus_out)
        self.bind("<Return>", lambda _e: self._key_invoke())
        self.bind("<space>", lambda _e: self._key_invoke())
        self._draw()

    # -- state ---------------------------------------------------------

    @property
    def enabled(self) -> bool:
        return self._enabled

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = bool(enabled)
        if not self._enabled:
            self._hover = False
            self._pressed = False
        self.configure(cursor="hand2" if self._enabled else "arrow")
        self._draw()

    def set_text(self, text: str) -> None:
        self.text = text
        if self._fixed_width is None:
            width = self._measure_font.measure(text) + self._pad_x * 2 + 8
            self.configure(width=max(width, 64))
        self._draw()

    def invoke(self) -> None:
        if self._enabled and self._command is not None:
            self._command()

    # -- events --------------------------------------------------------

    def _key_invoke(self) -> str:
        if self._enabled:
            self.invoke()
        return "break"

    def _on_enter(self, _event: tk.Event) -> None:
        self._hover = True
        self._draw()

    def _on_leave(self, _event: tk.Event) -> None:
        self._hover = False
        self._pressed = False
        self._draw()

    def _on_press(self, event: tk.Event) -> None:
        if self._enabled:
            self.focus_set()
            self._pressed = True
            self._draw()

    def _on_release(self, event: tk.Event) -> None:
        if not self._enabled or not self._pressed:
            return
        self._pressed = False
        inside = 0 <= event.x <= self.winfo_width() and 0 <= event.y <= self.winfo_height()
        self._draw()
        if inside:
            self.invoke()

    def _on_focus_in(self, _event: tk.Event) -> None:
        self._focused = True
        self._draw()

    def _on_focus_out(self, _event: tk.Event) -> None:
        self._focused = False
        self._pressed = False
        self._draw()

    # -- drawing -------------------------------------------------------

    def _palette(self) -> tuple[str, str, str]:
        """Return (fill, border, text) for the current state."""
        bg = self._parent_bg
        kind = self._kind
        if not self._enabled:
            disabled_text = blend(bg, COLORS.on_surface, 0.38)
            if kind in ("filled", "tonal"):
                return blend(bg, COLORS.on_surface, 0.12), "", disabled_text
            if kind == "outlined":
                return bg, blend(bg, COLORS.on_surface, 0.12), disabled_text
            return bg, "", disabled_text

        if kind == "filled":
            fill = COLORS.primary
            text = COLORS.on_primary
        elif kind == "tonal":
            fill = COLORS.secondary_container
            text = COLORS.on_secondary_container
        elif kind == "outlined":
            fill = bg
            text = COLORS.primary
        else:
            fill = bg
            text = COLORS.primary

        if self._hover and not self._pressed:
            if kind == "filled":
                fill = blend(COLORS.primary, COLORS.on_primary, 0.08)
            elif kind == "tonal":
                fill = blend(COLORS.secondary_container, COLORS.on_secondary_container, 0.08)
            else:
                fill = blend(bg, COLORS.primary, 0.08)
        elif self._pressed:
            if kind == "filled":
                fill = blend(COLORS.primary, COLORS.on_primary, 0.14)
            elif kind == "tonal":
                fill = blend(COLORS.secondary_container, COLORS.on_secondary_container, 0.14)
            else:
                fill = blend(bg, COLORS.primary, 0.14)

        border = ""
        if kind == "outlined":
            border = COLORS.outline
        return fill, border, text

    def _draw(self) -> None:
        self.delete("all")
        width = max(self.winfo_width(), int(self.cget("width")), 2)
        height = max(self.winfo_height(), int(self.cget("height")), 2)
        fill, border, text = self._palette()
        margin = 4
        x1, y1, x2, y2 = margin, margin, width - margin, height - margin
        radius = (y2 - y1) / 2
        if self._focused and self._enabled:
            round_rect(self, 1, 1, width - 1, height - 1, radius + 3,
                       fill="", outline=COLORS.primary, width=2)
        if fill != self._parent_bg or border:
            round_rect(self, x1, y1, x2, y2, radius, fill=fill,
                       outline=border if border else "", width=2 if border else 0)
        self.create_text(width / 2, height / 2, text=self.text, font=self._font,
                         fill=text, anchor="center")


_TEXT_FIELD_BASE_LINESPACE = 16


def text_field_geometry(entry_linespace: int, label_linespace: int, helper_linespace: int, *,
                        dense: bool = False) -> dict[str, int]:
    """Derive filled text field geometry from font line heights.

    Height, label and entry positions, padding, top radius and indicator widths
    all come from the measured label, entry and helper font metrics. They scale
    together when the display font scale changes.
    """
    entry_ls = max(1, int(entry_linespace))
    label_ls = max(1, int(label_linespace))
    helper_ls = max(1, int(helper_linespace))
    top = round(label_ls * (0.36 if dense else 0.50))
    gap = round(label_ls * (0.21 if dense else 0.36))
    entry_h = entry_ls + round(entry_ls * 0.50)
    bottom = max(2, round(entry_ls * 0.125))
    pad_x = max(6, round(entry_ls * 0.75))
    label_x = pad_x + max(2, round(entry_ls * 0.25))
    return {
        "height": top + label_ls + gap + entry_h + bottom,
        "label_y": top,
        "label_x": label_x,
        "pad_x": pad_x,
        "entry_y": top + label_ls + gap,
        "entry_h": entry_h,
        "radius": max(4, round(entry_ls * 0.50)),
        "helper_gap": max(2, round(helper_ls * 0.27)),
        "underline_width": max(1, round(entry_ls * 0.0625)),
        "focus_width": max(2, round(entry_ls * 0.125)),
        "insert_width": max(1, round(entry_ls * 0.125)),
    }


class M3TextArea(tk.Frame):
    """Filled multiline field with an inset label and focus border."""

    def __init__(self, parent: tk.Misc, label: str, variable: tk.StringVar, *,
                 helper: str = "", height: int = 3,
                 font: tuple[str, int, str] | None = None,
                 label_font: tuple[str, int, str] | None = None,
                 helper_font: tuple[str, int, str] | None = None) -> None:
        self._parent_bg = parent_bg(parent)
        super().__init__(parent, bg=self._parent_bg)
        self.var = variable
        self._font = font or ("DejaVu Sans", 10, "normal")
        self._label_font = label_font or ("DejaVu Sans", 8, "normal")
        self._helper_font = helper_font or ("DejaVu Sans", 9, "normal")
        self._syncing = False
        self.box = tk.Frame(
            self, bg=COLORS.surface_container_highest, highlightthickness=1,
            highlightbackground=COLORS.surface_container_highest,
            highlightcolor=COLORS.primary, bd=0,
        )
        self.box.pack(fill="x")
        self.label = tk.Label(
            self.box, text=label, font=self._label_font, fg=COLORS.on_surface_variant,
            bg=COLORS.surface_container_highest, anchor="w",
        )
        self.label.pack(fill="x", padx=12, pady=(8, 0))
        self.text = tk.Text(
            self.box, width=1, height=height, wrap="word", font=self._font,
            bg=COLORS.surface_container_highest, fg=COLORS.on_surface,
            insertbackground=COLORS.primary, selectbackground=COLORS.primary,
            selectforeground=COLORS.on_primary, relief="flat", bd=0,
            highlightthickness=0, padx=0, pady=0, undo=True,
        )
        self.text.pack(fill="x", padx=12, pady=(4, 10))
        self.text.insert("1.0", variable.get())
        self.text.edit_modified(False)
        self.text.bind("<<Modified>>", self._on_modified)
        self.text.bind("<FocusIn>", self._on_focus_in)
        self.text.bind("<FocusOut>", self._on_focus_out)
        self.helper_lbl: tk.Label | None = None
        self._helper_wrap = 200
        if helper:
            self.helper_lbl = tk.Label(
                self, text=helper, font=self._helper_font, fg=COLORS.on_surface_variant,
                bg=self._parent_bg, justify="left", anchor="w", width=1,
                wraplength=self._helper_wrap,
            )
            self.helper_lbl.pack(fill="x", pady=(4, 0))
            self.bind("<Configure>", self._on_frame_configure)
        variable.trace_add("write", self._on_var)

    def _on_frame_configure(self, event: tk.Event) -> None:
        if self.helper_lbl is None:
            return
        wrap = max(80, int(event.width))
        if wrap != self._helper_wrap:
            self._helper_wrap = wrap
            self.helper_lbl.configure(wraplength=wrap)

    def _on_modified(self, _event: tk.Event) -> None:
        if self._syncing or not self.text.edit_modified():
            return
        self._syncing = True
        try:
            self.var.set(self.text.get("1.0", "end-1c"))
        finally:
            self._syncing = False
        self.text.edit_modified(False)

    def _on_var(self, *_args: object) -> None:
        if self._syncing:
            return
        value = self.var.get()
        if self.text.get("1.0", "end-1c") == value:
            return
        self._syncing = True
        try:
            self.text.delete("1.0", "end")
            self.text.insert("1.0", value)
            self.text.edit_modified(False)
        finally:
            self._syncing = False

    def _on_focus_in(self, _event: tk.Event) -> None:
        self.box.configure(highlightbackground=COLORS.primary)

    def _on_focus_out(self, _event: tk.Event) -> None:
        self.box.configure(highlightbackground=COLORS.surface_container_highest)


class M3TextField(tk.Frame):
    """Filled text field with an inset label, focus indicator and helper text.

    Geometry follows the measured label, entry and helper font metrics. The
    helper wraps to the field width, so it also follows window resizing.
    """

    def __init__(self, parent: tk.Misc, label: str, variable: tk.StringVar, *,
                 helper: str = "", dense: bool = False,
                 font: tuple[str, int, str] | None = None,
                 label_font: tuple[str, int, str] | None = None,
                 helper_font: tuple[str, int, str] | None = None) -> None:
        self._parent_bg = parent_bg(parent)
        super().__init__(parent, bg=self._parent_bg)
        self.var = variable
        self.label_text = label
        self._font = font or ("DejaVu Sans", 10, "normal")
        self._label_font = label_font or ("DejaVu Sans", 8, "normal")
        self._helper_font = helper_font or ("DejaVu Sans", 9, "normal")
        self._focused = False
        self._width = 240
        self._helper_wrap = 0

        top = parent.winfo_toplevel()
        entry_ls = max(1, tkfont.Font(root=top, font=self._font).metrics("linespace"))
        label_ls = max(1, tkfont.Font(root=top, font=self._label_font).metrics("linespace"))
        helper_ls = max(1, tkfont.Font(root=top, font=self._helper_font).metrics("linespace"))
        self._entry_ls = entry_ls
        geometry = text_field_geometry(entry_ls, label_ls, helper_ls, dense=dense)
        self._height = geometry["height"]
        self._label_x = geometry["label_x"]
        self._label_y = geometry["label_y"]
        self._pad_x = geometry["pad_x"]
        self._entry_y = geometry["entry_y"]
        self._entry_h = geometry["entry_h"]
        self._radius = geometry["radius"]
        self._helper_gap = geometry["helper_gap"]
        self._underline_width = geometry["underline_width"]
        self._focus_width = geometry["focus_width"]

        self.canvas = tk.Canvas(self, width=40, height=self._height, bg=self._parent_bg,
                                highlightthickness=0, bd=0, cursor="xterm")
        self.canvas.pack(fill="x")
        self.entry = tk.Entry(
            self.canvas, textvariable=variable, font=self._font,
            bg=COLORS.surface_container_highest, fg=COLORS.on_surface,
            insertbackground=COLORS.primary, insertwidth=geometry["insert_width"],
            selectbackground=COLORS.primary, selectforeground=COLORS.on_primary,
            relief="flat", bd=0, highlightthickness=0, disabledbackground=COLORS.surface_container_highest,
        )
        start_w = max(16, self._width - self._pad_x * 2)
        self._window = self.canvas.create_window(self._pad_x, self._entry_y, anchor="nw", window=self.entry,
                                                 width=start_w, height=self._entry_h)
        self._label_item = self.canvas.create_text(self._label_x, self._label_y, text=label, anchor="nw",
                                                   font=self._label_font, fill=COLORS.on_surface_variant)
        self._underline = self.canvas.create_line(0, self._height - 1, self._width, self._height - 1,
                                                  fill=COLORS.outline, width=self._underline_width)
        self._bg_items: list[int] = []

        self.helper_lbl: tk.Label | None = None
        if helper:
            # Start narrow so the field never forces its row wider than the
            # available space. The frame Configure handler then wraps the
            # helper to the actual field width assigned by the layout.
            initial_wrap = max(80, round(180 * entry_ls / _TEXT_FIELD_BASE_LINESPACE))
            self._helper_wrap = initial_wrap
            self.helper_lbl = tk.Label(self, text=helper, font=self._helper_font,
                                       fg=COLORS.on_surface_variant, bg=self._parent_bg,
                                       justify="left", anchor="w", width=1,
                                       wraplength=initial_wrap)
            self.helper_lbl.pack(fill="x", padx=(self._label_x, 0), pady=(self._helper_gap, 0))
            self.bind("<Configure>", self._on_frame_configure)

        self.canvas.bind("<Configure>", self._on_configure)
        self.canvas.bind("<Button-1>", lambda _e: self.entry.focus_set())
        self.entry.bind("<FocusIn>", self._on_focus_in)
        self.entry.bind("<FocusOut>", self._on_focus_out)

    def _on_frame_configure(self, event: tk.Event) -> None:
        if self.helper_lbl is None:
            return
        wrap = max(80, int(event.width) - self._label_x - 1)
        if wrap != self._helper_wrap:
            self._helper_wrap = wrap
            self.helper_lbl.configure(wraplength=wrap)

    def _on_configure(self, event: tk.Event) -> None:
        self._width = max(int(event.width), 40)
        self._layout()

    def _layout(self) -> None:
        width = self._width
        height = self._height
        radius = self._radius
        for item in self._bg_items:
            self.canvas.delete(item)
        self._bg_items = [
            self.canvas.create_rectangle(0, radius, width, height, fill=COLORS.surface_container_highest, outline=""),
            self.canvas.create_rectangle(radius, 0, max(radius, width - radius), radius,
                                         fill=COLORS.surface_container_highest, outline=""),
            self.canvas.create_oval(0, 0, radius * 2, radius * 2, fill=COLORS.surface_container_highest, outline=""),
            self.canvas.create_oval(width - radius * 2, 0, width, radius * 2, fill=COLORS.surface_container_highest, outline=""),
        ]
        for item in self._bg_items:
            self.canvas.tag_lower(item)
        self.canvas.coords(self._window, self._pad_x, self._entry_y)
        self.canvas.itemconfigure(self._window, width=max(16, width - self._pad_x * 2), height=self._entry_h)
        self.canvas.coords(self._underline, 0, height - 1, width, height - 1)

    def _on_focus_in(self, _event: tk.Event) -> None:
        self._focused = True
        self.canvas.itemconfigure(self._underline, fill=COLORS.primary, width=self._focus_width)
        self.canvas.itemconfigure(self._label_item, fill=COLORS.primary)

    def _on_focus_out(self, _event: tk.Event) -> None:
        self._focused = False
        self.canvas.itemconfigure(self._underline, fill=COLORS.outline, width=self._underline_width)
        self.canvas.itemconfigure(self._label_item, fill=COLORS.on_surface_variant)


class M3Check(tk.Frame):
    """Checkbox with a visible label, optional description and keyboard focus."""

    def __init__(self, parent: tk.Misc, text: str, variable: tk.BooleanVar, *,
                 description: str = "", bg_color: str | None = None, hover_bg: str | None = None,
                 font: tuple[str, int, str] | None = None,
                 desc_font: tuple[str, int, str] | None = None,
                 padx: int = 4, pady: int = 6, wraplength: int = 760) -> None:
        self.var = variable
        self._bg = bg_color or parent_bg(parent)
        self._hover_bg = hover_bg or (
            COLORS.surface_container_high if self._bg == COLORS.surface_container_low
            else COLORS.surface_container_low
        )
        self._font = font or ("DejaVu Sans", 10, "normal")
        self._desc_font = desc_font or ("DejaVu Sans", 9, "normal")
        self._hover = False
        super().__init__(parent, bg=self._bg, cursor="hand2")

        self.box = tk.Canvas(self, width=24, height=24, bg=self._bg,
                             highlightthickness=0, bd=0, takefocus=1, cursor="hand2")
        self.box.pack(side="left", anchor="n", padx=(padx, 0), pady=(pady + 1, pady))
        texts = tk.Frame(self, bg=self._bg)
        texts.pack(side="left", fill="x", expand=True, padx=(10, padx), pady=(pady, pady))
        self.title_lbl = tk.Label(texts, text=text, font=self._font, fg=COLORS.on_surface,
                                  bg=self._bg, anchor="w", justify="left")
        self.title_lbl.pack(anchor="w")
        self.desc_lbl: tk.Label | None = None
        if description:
            self.desc_lbl = tk.Label(texts, text=description, font=self._desc_font,
                                     fg=COLORS.on_surface_variant, bg=self._bg,
                                     anchor="w", justify="left", width=1, wraplength=wraplength)
            self.desc_lbl.pack(fill="x", pady=(1, 0))
            texts.bind("<Configure>", self._on_texts_configure)
        self._texts = texts
        for widget in (self, self.box, texts, self.title_lbl, *([] if self.desc_lbl is None else [self.desc_lbl])):
            widget.bind("<Button-1>", self._on_click)
            widget.bind("<Enter>", lambda _e: self._set_hover(True))
            widget.bind("<Leave>", lambda _e: self._set_hover(False))
        self.box.bind("<Return>", lambda _e: self._toggle())
        self.box.bind("<space>", lambda _e: self._toggle())
        self.box.bind("<FocusIn>", lambda _e: self._draw())
        self.box.bind("<FocusOut>", lambda _e: self._draw())
        self._trace = variable.trace_add("write", lambda *_a: self._draw())
        self._draw()

    def _on_texts_configure(self, event: tk.Event) -> None:
        if self.desc_lbl is not None:
            wrap = max(80, int(event.width))
            if int(float(self.desc_lbl.cget("wraplength"))) != wrap:
                self.desc_lbl.configure(wraplength=wrap)

    def _set_hover(self, hover: bool) -> None:
        if self._hover == hover:
            return
        self._hover = hover
        color = self._hover_bg if hover else self._bg
        for widget in (self, self._texts, self.title_lbl, self.desc_lbl):
            if widget is not None:
                widget.configure(bg=color)
        self.box.configure(bg=color)
        self._draw()

    def _toggle(self) -> str:
        self.var.set(not bool(self.var.get()))
        return "break"

    def _on_click(self, _event: tk.Event) -> None:
        self.box.focus_set()
        self._toggle()

    def _draw(self) -> None:
        self.box.delete("all")
        checked = bool(self.var.get())
        outline = COLORS.primary if checked else COLORS.on_surface_variant
        round_rect(self.box, 2, 2, 22, 22, 3, fill=COLORS.primary if checked else "", outline=outline, width=2)
        if checked:
            self.box.create_line(6.5, 12, 10, 15.5, 17.5, 8, fill=COLORS.on_primary, width=2.5,
                                 capstyle=tk.ROUND, joinstyle=tk.ROUND)
        if self.box.focus_get() == self.box:
            round_rect(self.box, 0.5, 0.5, 23.5, 23.5, 5, fill="", outline=COLORS.primary, width=2)


class M3RadioRow(tk.Frame):
    """A selectable row with a radio indicator, supporting text and trailing flag."""

    def __init__(self, parent: tk.Misc, value: str, title: str, description: str, flag: str, *,
                 command: Callable[[str], None], selected: bool = False, recommended: bool = False,
                 font: tuple[str, int, str] | None = None,
                 desc_font: tuple[str, int, str] | None = None,
                 label_font: tuple[str, int, str] | None = None) -> None:
        self.value = value
        self._command = command
        self._selected = selected
        self._font = font or ("DejaVu Sans", 11, "bold")
        self._desc_font = desc_font or ("DejaVu Sans", 9, "normal")
        self._label_font = label_font or ("DejaVu Sans", 9, "normal")
        self._labels: list[tuple[tk.Label, str]] = []
        super().__init__(parent, takefocus=1, highlightthickness=2, highlightcolor=COLORS.primary,
                         bd=0, cursor="hand2")

        self.radio = tk.Canvas(self, width=24, height=24, highlightthickness=0, bd=0, cursor="hand2")
        self.radio.pack(side="left", anchor="n", padx=(14, 12), pady=(14, 0))
        self._flag_lbl = tk.Label(self, text=flag, font=self._label_font, anchor="e", justify="right")
        self._flag_lbl.pack(side="right", anchor="n", padx=(8, 16), pady=(16, 0))
        texts = tk.Frame(self, cursor="hand2")
        texts.pack(side="left", fill="x", expand=True, pady=12)
        top = tk.Frame(texts, cursor="hand2")
        top.pack(fill="x")
        self._title_lbl = tk.Label(top, text=title, font=self._font, anchor="w", cursor="hand2")
        self._title_lbl.pack(side="left")
        self._labels.append((self._title_lbl, "title"))
        self._recommended_lbl: tk.Label | None = None
        if recommended:
            self._recommended_lbl = tk.Label(top, text="Recommended", font=self._label_font,
                                             anchor="w", cursor="hand2")
            self._recommended_lbl.pack(side="left", padx=(10, 0))
            self._labels.append((self._recommended_lbl, "recommended"))
        self._desc_lbl = tk.Label(texts, text=description, font=self._desc_font, anchor="w",
                                  justify="left", wraplength=760, cursor="hand2")
        self._desc_lbl.pack(anchor="w", pady=(2, 0))
        self._labels.append((self._desc_lbl, "desc"))
        self._labels.append((self._flag_lbl, "flag"))
        self._frames = [self, texts, top]
        self._click_widgets = [self, self.radio, texts, top, self._title_lbl, self._desc_lbl, self._flag_lbl]
        if self._recommended_lbl is not None:
            self._click_widgets.append(self._recommended_lbl)
        for widget in self._click_widgets:
            widget.bind("<Button-1>", self._on_click)
        self.bind("<Return>", lambda _e: self._activate())
        self.bind("<space>", lambda _e: self._activate())
        self.bind("<FocusIn>", lambda _e: self.configure(highlightbackground=COLORS.primary))
        self.bind("<FocusOut>", lambda _e: self.configure(highlightbackground=self._row_bg()))
        self._apply()

    def _row_bg(self) -> str:
        return COLORS.secondary_container if self._selected else COLORS.surface_container_low

    def _on_click(self, _event: tk.Event) -> None:
        self.focus_set()
        self._activate()

    def _activate(self) -> str:
        self._command(self.value)
        return "break"

    def set_selected(self, selected: bool) -> None:
        self._selected = bool(selected)
        if self.focus_get() != self:
            self.configure(highlightbackground=COLORS.secondary_container if self._selected else COLORS.surface_container_low)
        self._apply()

    def _apply(self) -> None:
        bg = self._row_bg()
        for frame in self._frames:
            frame.configure(bg=bg)
        self.radio.configure(bg=bg)
        self.configure(bg=bg, highlightbackground=COLORS.primary if self.focus_get() == self else bg)
        for label, role in self._labels:
            if self._selected:
                color = COLORS.on_secondary_container
            elif role == "title":
                color = COLORS.on_surface
            else:
                color = COLORS.on_surface_variant
            label.configure(bg=bg, fg=color)
        self._draw_radio(bg)

    def _draw_radio(self, bg: str) -> None:
        self.radio.delete("all")
        self.radio.configure(bg=bg)
        if self._selected:
            self.radio.create_oval(3, 3, 21, 21, outline=COLORS.primary, width=2)
            self.radio.create_oval(8, 8, 16, 16, fill=COLORS.primary, outline="")
        else:
            self.radio.create_oval(3, 3, 21, 21, outline=COLORS.on_surface_variant, width=2)


class M3Switch(tk.Frame):
    """Switch with a visible label; click or Space toggles it."""

    def __init__(self, parent: tk.Misc, text: str, variable: tk.BooleanVar, *,
                 bg_color: str | None = None,
                 font: tuple[str, int, str] | None = None) -> None:
        self.var = variable
        self._bg = bg_color or parent_bg(parent)
        self._font = font or ("DejaVu Sans", 10, "normal")
        self._hover = False
        super().__init__(parent, bg=self._bg, cursor="hand2")
        self.track = tk.Canvas(self, width=60, height=36, bg=self._bg, highlightthickness=0,
                               bd=0, takefocus=1, cursor="hand2")
        self.track.pack(side="left")
        self.label = tk.Label(self, text=text, font=self._font, fg=COLORS.on_surface,
                              bg=self._bg, cursor="hand2")
        self.label.pack(side="left", padx=(6, 0))
        for widget in (self, self.track, self.label):
            widget.bind("<Button-1>", self._on_click)
            widget.bind("<Enter>", lambda _e: self._set_hover(True))
            widget.bind("<Leave>", lambda _e: self._set_hover(False))
        self.track.bind("<Return>", lambda _e: self._toggle())
        self.track.bind("<space>", lambda _e: self._toggle())
        self.track.bind("<FocusIn>", lambda _e: self._draw())
        self.track.bind("<FocusOut>", lambda _e: self._draw())
        self._trace = variable.trace_add("write", lambda *_a: self._draw())
        self._draw()

    def _set_hover(self, hover: bool) -> None:
        if self._hover == hover:
            return
        self._hover = hover
        self._draw()

    def _on_click(self, _event: tk.Event) -> None:
        self.track.focus_set()
        self._toggle()

    def _toggle(self) -> str:
        self.var.set(not bool(self.var.get()))
        return "break"

    def _draw(self) -> None:
        self.track.delete("all")
        on = bool(self.var.get())
        if on:
            fill = blend(COLORS.primary, COLORS.on_primary, 0.08) if self._hover else COLORS.primary
            round_rect(self.track, 4, 8, 56, 28, 10, fill=fill, outline="")
            self.track.create_oval(36, 8, 56, 28, fill=COLORS.on_primary, outline="")
        else:
            fill = COLORS.surface_container_highest if not self._hover else blend(COLORS.surface_container_highest, COLORS.on_surface, 0.08)
            outline = COLORS.on_surface if self._hover else COLORS.outline
            round_rect(self.track, 4, 8, 56, 28, 10, fill=fill, outline=outline, width=2)
            self.track.create_oval(6, 10, 22, 26, fill=outline, outline="")
        if self.track.focus_get() == self.track:
            round_rect(self.track, 1, 4, 59, 32, 14, fill="", outline=COLORS.primary, width=2)


class M3Swatch(tk.Canvas):
    """Circular color preset with selected, hover, focus and pressed states."""

    def __init__(self, parent: tk.Misc, color: str, name: str, *, selected: bool,
                 command: Callable[[str], None], bg_color: str | None = None,
                 size: int = 36) -> None:
        self.color = color
        self.name = name
        self._selected = selected
        self._command = command
        self._bg = bg_color or parent_bg(parent)
        self._size = size
        self._hover = False
        super().__init__(parent, width=size, height=size, bg=self._bg, highlightthickness=0,
                         bd=0, takefocus=1, cursor="hand2")
        self.bind("<Button-1>", self._on_click)
        self.bind("<Return>", self._on_key)
        self.bind("<space>", self._on_key)
        self.bind("<Enter>", lambda _e: self._set_hover(True))
        self.bind("<Leave>", lambda _e: self._set_hover(False))
        self.bind("<FocusIn>", lambda _e: self._draw())
        self.bind("<FocusOut>", lambda _e: self._draw())
        self._draw()

    def _on_click(self, _event: tk.Event) -> None:
        self.focus_set()
        self._command(self.color)

    def _on_key(self, _event: tk.Event) -> str:
        self._command(self.color)
        return "break"

    def _set_hover(self, hover: bool) -> None:
        if self._hover != hover:
            self._hover = hover
            self._draw()

    def set_selected(self, selected: bool) -> None:
        if self._selected != selected:
            self._selected = selected
            self._draw()

    def set_color(self, color: str) -> None:
        if self.color != color:
            self.color = color
            self._draw()

    def _draw(self) -> None:
        self.delete("all")
        s = self._size
        center = s / 2
        if self.focus_get() == self:
            self.create_oval(1, 1, s - 1, s - 1, outline=COLORS.primary, width=2)
        ring = COLORS.primary if self._selected else (
            COLORS.on_surface_variant if self._hover else COLORS.outline_variant
        )
        self.create_oval(4, 4, s - 4, s - 4, outline=ring, width=2 if self._selected or self._hover else 1)
        self.create_oval(8, 8, s - 8, s - 8, fill=self.color, outline="")


class M3ProgressBar(tk.Canvas):
    """Linear determinate progress bar."""

    def __init__(self, parent: tk.Misc, *, height: int = 10,
                 bg_color: str | None = None) -> None:
        self._bg = bg_color or parent_bg(parent)
        self.value = 0.0
        super().__init__(parent, height=height, bg=self._bg, highlightthickness=0, bd=0)
        self.bind("<Configure>", lambda _e: self._draw())
        self._draw()

    def set(self, value: float) -> None:
        self.value = max(0.0, min(100.0, float(value)))
        self._draw()

    def _draw(self) -> None:
        self.delete("all")
        width = max(self.winfo_width(), 2)
        height = max(self.winfo_height(), 2)
        y1 = 1
        y2 = height - 1
        round_rect(self, 0, y1, width, y2, (y2 - y1) / 2, fill=COLORS.surface_container_highest, outline="")
        if self.value > 0:
            fill_width = max(y2 - y1, width * self.value / 100.0)
            fill_width = min(width, fill_width)
            round_rect(self, 0, y1, fill_width, y2, (y2 - y1) / 2, fill=COLORS.primary, outline="")


class StatusMark(tk.Canvas):
    """Small semantic status icon: ready check, error mark or neutral dot."""

    def __init__(self, parent: tk.Misc, *, size: int = 18, state: str = "neutral",
                 bg_color: str | None = None) -> None:
        self._bg = bg_color or parent_bg(parent)
        self._size = size
        self.state = state
        super().__init__(parent, width=size, height=size, bg=self._bg,
                         highlightthickness=0, bd=0)
        self._draw()

    def set_state(self, state: str) -> None:
        self.state = state
        self._draw()

    def _draw(self) -> None:
        self.delete("all")
        s = self._size
        if self.state == "ok":
            self.create_oval(1, 1, s - 1, s - 1, fill=COLORS.primary, outline="")
            self.create_line(s * 0.28, s * 0.52, s * 0.43, s * 0.67, s * 0.73, s * 0.35,
                             fill=COLORS.on_primary, width=2, capstyle=tk.ROUND, joinstyle=tk.ROUND)
        elif self.state == "error":
            self.create_oval(1, 1, s - 1, s - 1, fill=COLORS.error, outline="")
            self.create_line(s / 2, s * 0.28, s / 2, s * 0.56, fill=COLORS.on_error, width=2, capstyle=tk.ROUND)
            self.create_oval(s / 2 - 1.2, s * 0.68 - 1.2, s / 2 + 1.2, s * 0.68 + 1.2,
                             fill=COLORS.on_error, outline="")
        else:
            self.create_oval(3, 3, s - 3, s - 3, fill=COLORS.outline, outline="")
