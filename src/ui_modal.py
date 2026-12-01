# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Matt Geiger, Temple Consulting, LLC.
"""A pop-up drawn inside its full-screen window: the page behind is blurred and darkened, and a card sits in the
middle with a close icon at its top right (the look of FEED's dialogs). Clicking outside the card closes it too.

It is part of the window rather than a window of its own, so it can never open behind it or pile up on it.

GTK 3 cannot blur what is behind a widget, so the window draws itself once, at a quarter of its size, into a
picture that Pillow blurs (a true Gaussian blur, as in FEED) and darkens. A quarter-size picture keeps everything a
blur keeps, and a Pi 4 makes it in a fraction of a second (1.3.4: a full-screen screenshot from grim took about a
second). The card appears without a fade: GTK 3 redraws the whole screen in software for every step of a fade,
which a Pi shows at about one frame a second. If no picture can be made, the page is only darkened.
"""
from gi.repository import GdkPixbuf, GLib, Gtk

import ui_icons
import ui_screen

SHRINK = 4  # the window is drawn at a quarter of its size for the blur
BLUR = 2.5  # Gaussian radius at that size: about 10 screen pixels, as before
KEEP = 0.6  # brightness left behind the card (FEED: 40% black)

MODAL_CSS = b"""
box.modal-card {
  background-color: @bg_mid@;
  background-image: linear-gradient(to top, @card_bottom@, @surface@);
  border: 1px solid alpha(@border@, 0.85);
  border-radius: 20px;
  box-shadow: 0 6px 14px 0 rgba(0, 0, 0, 0.5);  /* a wide blurred shadow is slow to draw on a Pi */
  padding: 14px 22px 22px 22px;
}
button.modal-close { background: none; border: none; box-shadow: none; padding: 4px; min-height: 24px;
                    min-width: 24px; border-radius: 999px; }
button.modal-close image.lucide { color: @text_muted@; }
button.modal-close:hover image.lucide { color: @text@; }
eventbox.modal-dim { background-color: rgba(0, 0, 0, 0.6); }
"""


def _capture(window):
    """The window drawn at 1/SHRINK of its size, as a Pillow picture, or None."""
    try:
        import cairo
        from PIL import Image
        width, height = window.get_allocated_width(), window.get_allocated_height()
        small_w, small_h = max(1, width // SHRINK), max(1, height // SHRINK)
        surface = cairo.ImageSurface(cairo.FORMAT_RGB24, small_w, small_h)
        cr = cairo.Context(surface)
        cr.scale(small_w / width, small_h / height)
        window.size_allocate(window.get_allocation())  # finish any pending layout first, or GTK won't draw
        window.draw(cr)
        surface.flush()
        return Image.frombuffer("RGB", (small_w, small_h), bytes(surface.get_data()), "raw", "BGRX",
                                surface.get_stride(), 1)
    except (ImportError, AttributeError, TypeError, ValueError, ZeroDivisionError, MemoryError):
        return None


def _backdrop(window):
    """The blurred, darkened picture of the window at full size, or None."""
    small = _capture(window)
    if small is None:
        return None
    try:
        from PIL import Image, ImageFilter
        width, height = window.get_allocated_width(), window.get_allocated_height()
        soft = small.filter(ImageFilter.GaussianBlur(BLUR)).point(lambda v: int(v * KEEP))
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
        overlay.show_all()  # at once: no fade (see the top of this file)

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
