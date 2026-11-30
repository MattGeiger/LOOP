# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Matt Geiger, Temple Consulting, LLC.
"""A pop-up drawn inside its full-screen window: the page behind is blurred and darkened, and a card sits in the
middle with a close icon at its top right (the look of FEED's dialogs). Clicking outside the card closes it too.

It is part of the window rather than a window of its own, so it can never open behind it or pile up on it.

GTK 3 cannot blur what is behind a widget, so the screen is captured once as the card opens, blurred with Pillow
(a true Gaussian blur, as in FEED) and darkened. On the Pi's Wayland desktop the capture comes from grim; if no
capture or no Pillow is available, the page is only darkened.
"""
import subprocess

from gi.repository import Gdk, GdkPixbuf, GLib, Gtk

import ui_icons
import ui_screen

BLUR = 5  # Gaussian radius, applied at half size: about 10 screen pixels at 1080p
KEEP = 0.6  # brightness left behind the card (FEED: 40% black)
FADE_MS = 180

MODAL_CSS = b"""
box.modal-card {
  background-color: @bg_mid@;
  background-image: linear-gradient(to top, @card_bottom@, @surface@);
  border: 1px solid alpha(@border@, 0.85);
  border-radius: 20px;
  box-shadow: 0 12px 40px 0 rgba(0, 0, 0, 0.55);
  padding: 14px 22px 22px 22px;
}
button.modal-close { background: none; border: none; box-shadow: none; padding: 4px; min-height: 24px;
                    min-width: 24px; border-radius: 999px; }
button.modal-close image.lucide { color: @text_muted@; }
button.modal-close:hover image.lucide { color: @text@; }
eventbox.modal-dim { background-color: rgba(0, 0, 0, 0.6); }
"""


def _capture(window):
    """The window as it looks now (it fills the screen), or None."""
    width, height = window.get_allocated_width(), window.get_allocated_height()
    try:
        if "X11" in type(Gdk.Display.get_default()).__name__:
            return Gdk.pixbuf_get_from_window(window.get_window(), 0, 0, width, height)
        shot = subprocess.run(["grim", "-t", "ppm", "-"], capture_output=True, timeout=3, check=True).stdout
        loader = GdkPixbuf.PixbufLoader()
        loader.write(shot)
        loader.close()
        return loader.get_pixbuf()
    except (OSError, subprocess.SubprocessError, GLib.Error, TypeError, ValueError):
        return None


def _backdrop(window):
    """The blurred, darkened picture of the window, or None."""
    shot = _capture(window)
    if shot is None:
        return None
    try:
        from PIL import Image, ImageFilter
        width, height = window.get_allocated_width(), window.get_allocated_height()
        mode = "RGBA" if shot.get_has_alpha() else "RGB"
        picture = Image.frombuffer(mode, (shot.get_width(), shot.get_height()), shot.get_pixels(), "raw", mode,
                                   shot.get_rowstride(), 1).convert("RGB")
        soft = picture.reduce(2).filter(ImageFilter.GaussianBlur(BLUR)).point(lambda v: int(v * KEEP))
        data = soft.resize((width, height), Image.BILINEAR).tobytes()
        return GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(data), GdkPixbuf.Colorspace.RGB, False, 8, width,
                                               height, width * 3)
    except (ImportError, AttributeError, TypeError, ValueError, ZeroDivisionError, GLib.Error):
        return None


class Modal(Gtk.EventBox):
    """Subclass, build the content, then call open(window, content). destroy() closes it."""

    def __init__(self):
        super().__init__()
        self._window = self._page = self._overlay = self._card = None

    def open(self, window, content):
        other = getattr(window, "_loop_modal", None)
        if other is not None:
            other.destroy()
        picture = _backdrop(window)  # before anything changes on screen

        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        card.get_style_context().add_class("modal-card")
        close = Gtk.Button()  # the one control without a text label (docs/DESIGN_LANGUAGE.md)
        close.get_style_context().add_class("modal-close")
        close.set_relief(Gtk.ReliefStyle.NONE)
        close.add(ui_icons.Icon(ui_icons.ICONS["Close pop-up"], "card"))
        close.set_tooltip_text("Close")
        close.set_halign(Gtk.Align.END)
        close.connect("clicked", lambda *_: self.destroy())
        card.pack_start(close, False, False, 0)
        card.pack_start(content, True, True, 0)
        # Clicks on the card stop here; clicks around it reach self and close.
        holder = Gtk.EventBox()
        holder.set_visible_window(False)
        holder.set_above_child(False)
        holder.set_halign(Gtk.Align.CENTER)
        holder.set_valign(Gtk.Align.CENTER)
        holder.add(card)
        holder.connect("button-press-event", lambda *_: True)
        self._card = holder

        layers = Gtk.Overlay()
        layers.add(Gtk.Box())
        if picture is not None:
            layers.add_overlay(Gtk.Image.new_from_pixbuf(picture))
        else:
            self.get_style_context().add_class("modal-dim")
        layers.add_overlay(holder)
        self.add(layers)
        self.connect("button-press-event", self._outside)

        page = window.get_child()
        overlay = Gtk.Overlay()
        window.remove(page)
        overlay.add(page)
        overlay.add_overlay(self)
        window.add(overlay)
        self._window, self._page, self._overlay = window, page, overlay
        window._loop_modal = self
        ui_screen.scale_tree(card)
        overlay.show_all()
        self.set_opacity(0.0)
        self._fade(0)

    def _fade(self, done_ms):
        step = 30

        def tick():
            nonlocal done_ms
            done_ms += step
            self.set_opacity(min(1.0, done_ms / FADE_MS))
            return done_ms < FADE_MS
        GLib.timeout_add(step, tick)

    def _outside(self, *_):
        self.destroy()
        return True

    def present(self):
        """Already in front: it is part of its window."""

    def destroy(self):
        window, page, overlay = self._window, self._page, self._overlay
        self._window = self._page = self._overlay = None
        if window is not None:
            window._loop_modal = None
            overlay.remove(page)
            window.remove(overlay)
            window.add(page)
        Gtk.Widget.destroy(self)
        if overlay is not None:
            overlay.destroy()
