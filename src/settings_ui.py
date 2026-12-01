#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Matt Geiger, Temple Consulting, LLC.
"""The setup wizard and the Settings window: one set of forms for LOOP's settings (loop_settings.FIELDS).

SetupWizard (the `loop-setup-wizard` command; opens by itself at the first login after LOOP is installed, until a
display is set up) walks through Start, Organization, Video library, This display, Media, Colors, Self-healing and
Review, then saves. SettingsWindow (Staff Display Tools > Settings) shows the same pages for changes after setup.

Saving writes profile.json, site.json and any new pictures to a private folder, and the privileged helper
(`loop-maintenance-root settings`, behind the administrator password) checks them and runs loop-setup. Like
software updates, settings need Read/write Mode; in Read-only Mode, Settings sends you to Update Software.
Same look and click rules as the admin windows: instant feedback, repeat clicks ignored.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk, Pango  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import loop_profile  # noqa: E402
import loop_settings as S  # noqa: E402
import loop_state  # noqa: E402
import staff_admin  # noqa: E402
import ui_icons  # noqa: E402
import ui_screen  # noqa: E402
from staff_admin import _bold, _label  # noqa: E402

SETTINGS_CSS = b"""
entry {
  background-color: @surface@; background-image: none; color: @text@;
  border: 1px solid alpha(@border@, 0.85); border-radius: 10px; padding: 2px 10px;
  font-size: 12pt; min-height: 24px; box-shadow: none;
}
entry:focus { border-color: @border_hover@; }
entry.bad { border-color: @danger@; }
label.field-label { font-size: 12pt; color: @text@; }
label.field-help { font-size: 11pt; color: @text_muted@; }
label.field-error { font-size: 11pt; color: @danger@; }
label.field-file { font-size: 11pt; color: @text_soft@; }
button.choose { min-height: 24px; min-width: 24px; }  /* WCAG 2.2 target size */
combobox button {  /* Restart time: like the text boxes */
  font-size: 12pt; min-height: 24px; padding: 2px 10px; background-color: @surface@; background-image: none;
  color: @text@; border: 1px solid alpha(@border@, 0.85); border-radius: 10px; box-shadow: none;
}
button.choose {
  background-image: linear-gradient(to top, @card_bottom@, @surface@); border: 1px solid alpha(@border@, 0.85);
  border-radius: 999px; padding: 4px 14px; box-shadow: none; text-shadow: none;
}
button.choose label { font-size: 11pt; color: @text@; }
button.side-arrow { background: none; border: none; box-shadow: none; padding: 4px; min-height: 24px; min-width: 24px; }
button.side-arrow image.lucide, button.side-arrow label { color: @text@; }
button.side-arrow label { font-size: 11pt; }
button.side-arrow:hover image.lucide, button.side-arrow:hover label { color: @link@; }
button.side-arrow:disabled { opacity: 0.35; }
button.side-arrow.confirm image.lucide, button.side-arrow.confirm label { color: @accent@; }
button.color {
  background-image: linear-gradient(to top, @card_bottom@, @surface@); border: 1px solid alpha(@border@, 0.85);
  border-radius: 10px; padding: 4px 8px; box-shadow: none; min-height: 24px; min-width: 24px;
}
"""

SUMMARY_VALUE_CHARS = 56  # Review page: value column width in characters (fits the 1100 px window)
FULL_HEIGHT = 640  # design pixels (ui_screen): the tallest page fits at 720p
ARROW_PX = 72  # the side arrows, at the 1280x720 design size
ARROW_COLUMN = 104  # width kept on each side for them, shown or not, so the page never shifts
EDGE_PAD = 24  # screen edge to the arrow columns
ARROW_GAP = 32  # arrow columns to the page
WIZARD_LOCK = "loop-setup-wizard.pid"  # in the runtime folder while the wizard is open (the player waits)
SETTINGS_PAGES = [("start", "Start", "Keep this display's current settings, or start again from a standard set. A "
                                     "standard set replaces the organization details, names and colors; Save settings "
                                     "on the following pages applies it.")] + S.PAGES
PAGE_OF_STEP = {i + 1: page for i, (page, _t, _i) in enumerate(S.PAGES)}  # step 0 is Start
WIZARD_STEPS = ["Start"] + [title for _p, title, _i in S.PAGES] + ["Review"]
REVIEW = len(WIZARD_STEPS) - 1  # the last step; "done" is the one after it
CURRENT = "current"  # the Start choice that keeps what the display has now
PROFILE_NOTES = {"default": "LOOP's own look (Temple Consulting). Change the pictures and colors to your own.",
                 CURRENT: "Keep what this display has now."}


def _same(value):
    return "" if value is None else str(value).strip()


def runtime_dir():
    return os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"


def usb_drives():
    """[(device, description)] for whole USB disks."""
    try:
        out = subprocess.run(["lsblk", "-J", "-d", "-o", "NAME,SIZE,MODEL,TRAN,TYPE,LABEL"], capture_output=True,
                             text=True, timeout=10).stdout
        disks = json.loads(out).get("blockdevices", [])
    except (OSError, ValueError, subprocess.SubprocessError):
        return []
    in_use = data_drive_disk()
    return [(f"/dev/{d['name']}", f"{(d.get('model') or 'USB drive').strip()}, {d.get('size', '?')} (/dev/{d['name']})")
            for d in disks if d.get("tran") == "usb" and d.get("type") == "disk" and d["name"] != in_use]


def data_drive_disk():
    """The disk (for example "sda") holding the data folder now, or None."""
    try:
        src = subprocess.run(["findmnt", "-n", "-o", "SOURCE", loop_profile.data_mount()], capture_output=True,
                             text=True, timeout=5).stdout.strip()
        if not src:
            return None
        return subprocess.run(["lsblk", "-n", "-d", "-o", "PKNAME", src], capture_output=True, text=True,
                              timeout=5).stdout.strip() or os.path.basename(src)
    except (OSError, subprocess.SubprocessError):
        return None


def takes_video(opt):
    return any(t in loop_profile.VIDEO_TYPES for t in opt.get("types", ()))


class Form(Gtk.Box):
    """The fields of one page, with their help text and any problem shown under each."""

    def __init__(self, window, page, values, files):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.window, self.page_id, self.values, self.files = window, page, values, files
        self.read_fns, self.error_labels, self.names, self.widgets = {}, {}, {}, {}
        self.color_entries, self.fix_buttons, self.suggestions = {}, {}, {}
        grid = Gtk.Grid(column_spacing=18, row_spacing=6)
        self.pack_start(grid, False, False, 0)
        row = 0
        stacked = page == "healing"  # option text on its own line; the switch below it, its description beside it
        for key, pg, kind, label, help_, _where, opt in S.FIELDS:
            if pg != page:
                continue
            if stacked:
                if opt.get("beside"):
                    continue  # drawn on its switch's line
                self._stacked_row(grid, row, key, kind, label, help_, opt)
                row += 1
                continue
            if kind == "toggle":  # a control: icon plus text (design language)
                name = ui_icons.IconLabel(label, "field-label", icon=ui_icons.ICONS[label],
                                          markup=_bold(label, "semibold"))
                name.set_halign(Gtk.Align.END)
            else:
                name = _label(label, "field-label", wrap=False, weight="semibold", xalign=1.0)
            name.set_valign(Gtk.Align.START)
            name.set_margin_top(4)
            self.names[key] = name
            grid.attach(name, 0, row, 1, 1)
            col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
            col.set_hexpand(True)
            widget = self._widget(key, kind, opt)
            self.widgets[key] = widget
            col.pack_start(widget, False, False, 0)
            if help_:
                h = _label(help_, "field-help")
                h.set_max_width_chars(46 if page == "colors" else 70)  # colors: beside the preview
                col.pack_start(h, False, False, 0)
            err = _label("", "field-error", weight="semibold")
            err.set_max_width_chars(46 if page == "colors" else 80)
            err.set_no_show_all(True)
            col.pack_start(err, False, False, 0)
            self.error_labels[key] = err
            grid.attach(col, 1, row, 1, 1)
            row += 1
        for key, *_rest, opt in S.FIELDS:  # a setting that only matters while another is on
            if key in self.widgets and opt.get("needs") in self.widgets:
                switch = self.widgets[opt["needs"]]
                follow = (lambda *_a, k=key, sw=switch: [w.set_sensitive(sw.get_active())
                                                         for w in (self.widgets[k], self.names[k])])
                switch.connect("notify::active", follow)
                follow()

    def _stacked_row(self, grid, row, key, kind, label, help_, opt):
        """One option, left-aligned: its icon and text, then its switch (or list) with the description to the right."""
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.set_margin_bottom(14)
        if kind == "toggle":  # a control: icon plus text (design language)
            name = ui_icons.IconLabel(label, "field-label", icon=ui_icons.ICONS[label], markup=_bold(label, "semibold"))
        else:
            name = _label(label, "field-label", wrap=False, weight="semibold")
        name.set_halign(Gtk.Align.START)
        self.names[key] = name
        box.pack_start(name, False, False, 0)
        line = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
        widget = self._widget(key, kind, opt)
        widget.set_valign(Gtk.Align.START)
        self.widgets[key] = widget
        line.pack_start(widget, False, False, 0)
        for k, _pg, kd, lb, _h, _w, o in S.FIELDS:  # a day or time that belongs to this switch, beside it
            if o.get("beside") == key:
                w = self._widget(k, kd, o)
                w.set_valign(Gtk.Align.START)
                w.set_tooltip_text(lb)
                self.widgets[k] = self.names[k] = w
                line.pack_start(w, False, False, 0)
        if help_:
            h = _label(help_, "field-help")
            h.set_max_width_chars(70)
            h.set_valign(Gtk.Align.START)
            line.pack_start(h, False, False, 0)
        box.pack_start(line, False, False, 0)
        err = _label("", "field-error", weight="semibold")
        err.set_max_width_chars(80)
        err.set_no_show_all(True)
        box.pack_start(err, False, False, 0)
        self.error_labels[key] = err
        grid.attach(box, 0, row, 1, 1)

    def _widget(self, key, kind, opt):
        val = self.values.get(key)
        if kind in ("text", "url"):
            e = Gtk.Entry()
            e.set_text("" if val is None else str(val))
            e.set_width_chars(46)
            e.set_max_length(opt.get("max", 300))
            e.connect("changed", lambda *_a, k=key: self.clear_error(k))
            self.read_fns[key] = e.get_text
            return e
        if kind == "int":
            sp = Gtk.SpinButton.new_with_range(opt.get("min", 0), opt.get("max", 100), 1)
            sp.set_value(int(val or opt.get("min", 0)))
            sp.set_halign(Gtk.Align.START)
            sp.connect("value-changed", lambda *_a, k=key: self.clear_error(k))
            self.read_fns[key] = sp.get_value_as_int
            return sp
        if kind == "rotate":
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            group, buttons = None, {}
            for deg, text in S.ROTATE_CHOICES:
                rb = Gtk.RadioButton.new_with_label_from_widget(group, f"{deg}°  {text}")
                group = group or rb
                rb.set_active(deg == val)
                rb.connect("toggled", lambda *_a, k=key: self.clear_error(k))
                buttons[deg] = rb
                box.pack_start(rb, False, False, 0)
            self.read_fns[key] = lambda: next((d for d, b in buttons.items() if b.get_active()), 0)
            return box
        if kind == "toggle":
            sw = Gtk.Switch()
            sw.set_active(bool(val))
            sw.set_halign(Gtk.Align.START)
            sw.set_valign(Gtk.Align.START)
            sw.connect("notify::active", lambda *_a, k=key: self.clear_error(k))
            self.read_fns[key] = sw.get_active
            return sw
        if kind in ("time", "day"):
            combo = Gtk.ComboBoxText()
            choices = S.DAY_CHOICES if kind == "day" else [(t, S.time_label(t)) for t in S.RESTART_TIMES]
            for v, text in choices:
                combo.append(v, text)
            combo.set_active_id(val if val in dict(choices) else choices[0][0])
            combo.set_halign(Gtk.Align.START)
            combo.connect("changed", lambda *_a, k=key: self.clear_error(k))
            self.read_fns[key] = combo.get_active_id
            return combo
        if kind == "color":
            box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            entry = Gtk.Entry()
            entry.set_width_chars(9)
            entry.set_max_length(7)
            entry.set_text(val or "")
            swatch = Gtk.ColorButton()
            swatch.get_style_context().add_class("color")
            swatch.set_use_alpha(False)
            self._set_swatch(swatch, val)

            def from_swatch(btn):
                c = btn.get_rgba()
                entry.set_text("#%02x%02x%02x" % (round(c.red * 255), round(c.green * 255), round(c.blue * 255)))

            def from_entry(e, k=key):
                self.clear_error(k)
                if S.is_color(e.get_text()):
                    self._set_swatch(swatch, e.get_text())
                    self.window.on_color_change()
            swatch.connect("color-set", from_swatch)
            entry.connect("changed", from_entry)
            box.pack_start(swatch, False, False, 0)
            box.pack_start(entry, False, False, 0)
            self.read_fns[key] = lambda: entry.get_text().strip()
            self.color_entries[key] = entry
            fix = Gtk.Button()  # one-click readable shade, shown only when the color fails
            fix.get_style_context().add_class("choose")
            fix.add(ui_icons.IconLabel("", "choose", icon=ui_icons.ICONS["Use readable"]))
            fix.set_no_show_all(True)
            fix.connect("clicked", lambda *_a, k=key: self.apply_suggestion(k))
            self.fix_buttons[key] = fix
            box.pack_start(fix, False, False, 0)
            return box
        if kind == "image":
            box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            btn = Gtk.Button()
            btn.get_style_context().add_class("choose")
            choose = "Choose a picture or video…" if takes_video(opt) else "Choose a picture…"
            btn.add(ui_icons.IconLabel(choose, "choose", markup=_bold(choose, "semibold")))
            shown = _label(self._file_text(key, opt), "field-file", wrap=False)
            shown.set_ellipsize(Pango.EllipsizeMode.MIDDLE)  # a long file name never widens the window
            shown.set_max_width_chars(48)
            btn.connect("clicked", lambda *_: self._choose(key, opt, shown))
            box.pack_start(btn, False, False, 0)
            box.pack_start(shown, False, False, 0)
            return box
        raise ValueError(kind)

    @staticmethod
    def _set_swatch(swatch, val):
        rgba = Gdk.RGBA()
        if S.is_color(val) and rgba.parse(val):
            swatch.set_rgba(rgba)

    def _file_text(self, key, opt):
        if self.files.get(key):
            return "New: " + os.path.basename(self.files[key])
        current = None
        for ext in opt["types"]:
            current = current or loop_profile.asset(f"{opt['name']}.{ext}")
        kept = "Current one kept" if takes_video(opt) else "Current picture kept"
        return kept if current else "None yet (LOOP's own is used)"

    def _choose(self, key, opt, shown):
        what = "picture or video" if takes_video(opt) else "picture"
        dlg = Gtk.FileChooserDialog(title=f"Choose a {what}", transient_for=self.window,
                                    action=Gtk.FileChooserAction.OPEN)
        dlg.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Use this file" if takes_video(opt) else "Use this picture",
                        Gtk.ResponseType.OK)
        dlg.set_keep_above(True)
        flt = Gtk.FileFilter()
        flt.set_name(", ".join(t.upper() for t in opt["types"]))
        for t in opt["types"]:
            flt.add_pattern(f"*.{t}")
            flt.add_pattern(f"*.{t.upper()}")
            if t == "jpg":
                flt.add_pattern("*.jpeg")
        dlg.add_filter(flt)
        if os.path.isdir(os.path.expanduser("~/Downloads")):
            dlg.set_current_folder(os.path.expanduser("~/Downloads"))
        if dlg.run() == Gtk.ResponseType.OK:
            path = dlg.get_filename()
            problem = S.picture_problem(path, opt["types"])
            if problem:
                self.show_errors({key: problem})
            else:
                self.files[key] = path
                shown.set_text(self._file_text(key, opt))
                self.show_errors({})
        dlg.destroy()

    def read(self):
        for key, fn in self.read_fns.items():
            self.values[key] = fn()
        self.values.update({k: v for k, v in self.files.items() if v})
        return self.values

    def update_suggestions(self, base, values=None):
        """Offer the nearest readable shade next to any color that fails its contrast check."""
        for key, entry in self.color_entries.items():
            fix = S.readable_suggestion(key, entry.get_text().strip(), base, values)
            self.suggestions[key] = fix
            btn = self.fix_buttons[key]
            if fix:
                btn.get_child().set_markup(f'<span weight="semibold">Use readable {fix}</span>')
                btn.get_child().show_all()
                btn.show()  # (show_all is ignored on a no-show-all widget)
            else:
                btn.hide()

    def apply_suggestion(self, key):
        if self.suggestions.get(key):
            self.color_entries[key].set_text(self.suggestions[key])

    def clear_error(self, key):
        lb = self.error_labels.get(key)
        if lb is not None and lb.get_visible():
            lb.set_visible(False)
            self.window.say("")

    def show_errors(self, errors):
        for key, lb in self.error_labels.items():
            text = errors.get(key, "")
            lb.set_markup(_bold(text, "semibold") if text else "")
            lb.set_visible(bool(text))


class Preview(Gtk.Box):
    """A small sample of Staff Display Tools in the chosen colors: heading, text, a card and the main button."""

    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.provider = Gtk.CssProvider()
        self.get_style_context().add_class("loop-preview")
        self.set_valign(Gtk.Align.START)
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), self.provider,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)
        self.connect("destroy", lambda *_: Gtk.StyleContext.remove_provider_for_screen(
            Gdk.Screen.get_default(), self.provider))
        self.pack_start(_label("PREVIEW", "pv-eyebrow", wrap=False, weight="semibold"), False, False, 0)
        self.pack_start(_label("Now showing", "pv-text", wrap=False, weight="semibold"), False, False, 0)
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        card.get_style_context().add_class("pv-card")
        head = ui_icons.IconLabel("Restart video", "pv-text", markup=_bold("Restart video"))
        head.set_halign(Gtk.Align.START)
        card.pack_start(head, False, False, 0)
        card.pack_start(_label("Use if the screen looks stuck.", "pv-muted", wrap=False), False, False, 0)
        self.pack_start(card, False, False, 0)
        self.pack_start(_label("Message text in the button color", "pv-msg", wrap=False, weight="bold"),
                        False, False, 0)
        pill = Gtk.Box()
        pill.get_style_context().add_class("pv-pill")
        pill.set_halign(Gtk.Align.START)
        pill.add(ui_icons.IconLabel("Start fullscreen playback", "pv-pill-text",
                                    markup=_bold("Start fullscreen playback")))
        self.pack_start(pill, False, False, 0)
        chips = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        chips.pack_start(_label("  Menu highlight  ", "pv-hl", wrap=False, weight="semibold"), False, False, 0)
        chips.pack_start(_label("  Desktop  ", "pv-desk", wrap=False, weight="semibold"), False, False, 0)
        self.pack_start(chips, False, False, 0)

    def update(self, theme, desktop, highlight):
        css = f"""
        box.loop-preview {{ background-color: {theme['bg_start']}; border-radius: 16px; padding: 14px 18px;
                           border: 1px solid {theme['border']};
                           background-image: linear-gradient(170deg, {theme['bg_start']}, {theme['bg_mid']},
                                                             {theme['bg_end']}); }}
        label.pv-eyebrow {{ color: {theme['text_muted']}; font-size: 11pt; letter-spacing: 3px; }}
        label.pv-text {{ color: {theme['text']}; font-size: 13pt; }}
        label.pv-muted {{ color: {theme['text_muted']}; font-size: 11pt; }}
        box.pv-card {{ background-image: linear-gradient(to top, {theme['card_bottom']}, {theme['surface']});
                      border: 1px solid {theme['border']}; border-radius: 14px; padding: 10px 14px; }}
        box.pv-pill {{ background-image: linear-gradient(to top, {theme['accent_deep']}, {theme['accent']});
                      border-radius: 999px; padding: 8px 20px; }}
        label.pv-pill-text {{ color: {theme['on_accent']}; font-size: 12pt; }}
        box.pv-pill image.lucide {{ color: {theme['on_accent']}; }}
        box.pv-card image.lucide {{ color: {theme['text']}; }}
        label.pv-msg {{ color: {theme['accent']}; font-size: 12pt; }}
        label.pv-desk {{ background-color: {desktop}; color: #ffffff; font-size: 11pt; padding: 4px 8px;
                        border-radius: 6px; border: 1px solid alpha(#ffffff, 0.25); }}
        label.pv-hl {{ background-color: {highlight}; color: #ffffff; font-size: 11pt; padding: 4px 8px;
                      border-radius: 6px; }}
        """
        self.provider.load_from_data(ui_screen.scale_css(css))


class ArrowFace(Gtk.Box):
    """A side arrow's picture, with words under it when it needs them ("Back to Home", or a confirmation)."""

    def __init__(self, icon):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.pack_start(ui_icons.Icon(icon, ARROW_PX), False, False, 0)
        self.words = Gtk.Label()
        self.words.set_line_wrap(True)
        self.words.set_max_width_chars(11)
        self.words.set_justify(Gtk.Justification.CENTER)
        self.words.set_no_show_all(True)
        self.pack_start(self.words, False, False, 0)

    def set_text(self, text):
        self.words.set_text(text)
        self.words.set_visible(bool(text))


class SettingsBase(staff_admin.AdminWindow):
    """Shared by the wizard and Settings: the values being edited, the forms, checking and saving."""

    def __init__(self, parent, title, subtitle):
        super().__init__(parent, title, subtitle)
        # Open at full size: under Wayland a window can't move itself, so one that grows after it is placed can
        # run off the bottom of the screen. The middle part fills the space and the buttons stay at the bottom.
        self.fit_max = ui_screen.screen_size()[1]  # full screen
        outer = self.fit_body.get_parent()
        outer.set_child_packing(self.fit_body, True, True, 0, Gtk.PackType.START)
        self.arrow_actions, self.arrows = {}, {}
        self._side_arrows(outer)
        self.values = S.current()
        self.files = {}  # field key -> chosen picture
        self.drive, self.erase_confirmed, self.drive_options = None, False, None
        self.form = None
        self.preview = None
        self.original_base = self.values.get("base") or "default"
        self.original_values = dict(self.values)  # what "Current settings" goes back to
        self.start_choice = self.applied_choice = CURRENT
        self.reset_pictures = False

    def _side_arrows(self, outer):
        """Back and Next sit in the middle of the left and right edges, with the page between them."""
        self.remove(outer)
        for side in ("start", "end"):
            getattr(outer, f"set_margin_{side}")(ARROW_GAP)
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        row.set_margin_start(EDGE_PAD)
        row.set_margin_end(EDGE_PAD)
        for key, name in (("back", "Back"), ("next", "Next")):
            column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            column.set_size_request(ARROW_COLUMN, -1)
            button = Gtk.Button()
            button.get_style_context().add_class("side-arrow")
            button.set_relief(Gtk.ReliefStyle.NONE)
            button.set_halign(Gtk.Align.CENTER)
            button.set_tooltip_text(name)
            button.add(ArrowFace(ui_icons.ICONS[name]))
            button.get_child().show_all()
            button.set_no_show_all(True)
            button.connect("clicked", lambda _b, key=key: self.press_arrow(key))
            column.pack_start(button, True, False, 0)  # halfway down
            self.arrows[key] = button
            row.pack_start(column, False, False, 0)
            if key == "back":
                row.pack_start(outer, True, True, 0)
        self.add(row)

    def set_arrows(self, back=None, next_=None, label="", shown=True):
        """back and next_: what each arrow does (None: muted). label: words under the left arrow."""
        self.arrow_actions = {"back": back, "next": next_}
        for key, button in self.arrows.items():
            button.set_visible(shown)
            button.set_sensitive(self.arrow_actions[key] is not None)
            button.get_style_context().remove_class("confirm")
        self.arrows["back"].get_child().set_text(label)
        self.arrows["back"].set_tooltip_text(label or "Back")

    def press_arrow(self, key):
        if self.busy:
            return self.say("Still working on that. One moment, please.")
        action = self.arrow_actions.get(key)
        if action:
            action()

    def back_home(self):
        """The first page's left arrow leaves; with unsaved changes it asks for a second click."""
        if not self.dirty():
            return self.destroy()
        self.twice(self.arrows["back"], "Click again to leave", "Your changes haven't been saved.", self.destroy)

    # --- unsaved changes
    def dirty(self):
        """True once something differs from what is saved."""
        values = dict(self.values)
        if self.form is not None:
            values.update({key: fn() for key, fn in self.form.read_fns.items()})
        keys = [key for key, _pg, kind, *_ in S.FIELDS if kind != "image"]
        if any(_same(values.get(key)) != _same(self.original_values.get(key)) for key in keys):
            return True
        if (values.get("base") or "default") != (self.original_values.get("base") or "default"):
            return True
        return bool(any(self.files.values()) or self.reset_pictures or self.erase_confirmed)

    def settle_baseline(self):
        """A field can read back in another shape than it was stored (an empty number, say): untouched fields
        are compared as the form reads them."""
        for key, fn in self.form.read_fns.items():
            if _same(self.values.get(key)) == _same(self.original_values.get(key)):
                self.values[key] = self.original_values[key] = fn()

    def form_for(self, page):
        if self.form is not None:
            self.form.read()
        self.form = Form(self, page, self.values, self.files)
        self.settle_baseline()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.preview = None
        if page == "colors":  # the preview sits beside the fields, so the page fits a 720p screen
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=20)
            row.pack_start(self.form, True, True, 0)
            self.preview = Preview()
            self.preview.set_size_request(330, -1)
            row.pack_end(self.preview, False, False, 0)
            box.pack_start(row, False, False, 0)
            GLib.idle_add(lambda: (self.on_color_change(), False)[1])
        else:
            box.pack_start(self.form, False, False, 0)
        return box

    def on_color_change(self):
        if self.preview is None or self.form is None:
            return
        vals = dict(self.values)
        for key, fn in self.form.read_fns.items():
            vals[key] = fn()
        base = S.base_config(vals.get("base") or S.base_name())
        theme = S.full_theme(vals)
        desktop = vals.get("colors.desktop") if S.is_color(vals.get("colors.desktop")) else base["colors"]["desktop"]
        highlight = vals.get("colors.accent") if S.is_color(vals.get("colors.accent")) else base["colors"]["accent"]
        self.preview.update(theme, desktop, highlight)
        self.form.update_suggestions(vals.get("base") or S.base_name(), vals)

    def page_errors(self, page):
        if self.form is not None:
            self.form.read()
        errors = S.validate(self.values)
        mine = {k: v for k, v in errors.items() if S.FIELD.get(k, (None, None))[1] == page}
        if self.form is not None:
            self.form.show_errors(mine)
        return mine, errors

    def save(self, on_saved):
        if self.form is not None:
            self.form.read()
        if self.drive_options is not None and self.drive_problem():
            self.unbusy(self.drive_problem())
            return
        errors = S.validate(self.values)
        if errors:
            first = next(iter(errors))
            self.unbusy("Some settings need attention: " + errors[first])
            self.goto_field(first, errors)
            return
        folder = None
        try:
            cache = os.path.expanduser("~/.cache")  # on disk: an idle video can be too big for the runtime folder
            os.makedirs(cache, exist_ok=True)
            folder = tempfile.mkdtemp(prefix="loop-settings-", dir=cache)
            profile, site = S.build(self.values, S.existing_site())
            json.dump(profile, open(os.path.join(folder, "profile.json"), "w"), indent=2)
            json.dump(site, open(os.path.join(folder, "site.json"), "w"), indent=2)
            if self.reset_pictures:
                open(os.path.join(folder, S.RESET_MARK), "w").close()
            for key, path in self.files.items():
                if path:
                    ext = os.path.splitext(path)[1].lower().replace(".jpeg", ".jpg")
                    shutil.copyfile(path, os.path.join(folder, S.FIELD[key][6]["name"] + ext))
        except OSError as e:
            if folder:
                shutil.rmtree(folder, ignore_errors=True)
            self.unbusy(f"Could not prepare the settings: {e}")
            return
        video = any(p and os.path.splitext(p)[1].lower().lstrip(".") in loop_profile.VIDEO_TYPES
                    for p in self.files.values())
        self.say("Saving. Type the administrator password when asked…" +
                 (" Preparing the idle video can take several minutes." if video else ""))
        args = ["settings", folder] + ([self.drive] if self.drive else [])

        def done(rc, out):
            shutil.rmtree(folder, ignore_errors=True)
            if rc == 0:
                loop_profile.load(refresh=True)
                on_saved(out)
            else:
                self.unbusy(staff_admin.problem(rc, out))
        staff_admin.run_root(args, done)

    def goto_field(self, key, errors):
        raise NotImplementedError

    def drive_picker(self):
        """The USB data drive: videos, the display's state and Performance history live on it, so they survive
        Read-only Mode and restarts. Required: setup can't finish without one."""
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        box.set_margin_top(6)
        box.pack_start(_label("USB data drive (videos, the display's state and Performance history)", "field-label",
                              weight="semibold"), False, False, 0)
        mount = loop_profile.data_mount()
        group, self.drive_buttons = None, {}
        options = []  # the choice is kept in self.drive as it is clicked: these widgets go when the page changes
        if os.path.ismount(mount):
            options.append((None, f"Keep the data drive already set up ({mount})"))
        options += [(dev, f"ERASE and use: {desc}") for dev, desc in usb_drives()]
        self.drive_options = options
        if not options:
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            row.pack_start(_label("No USB drive found. Plug one in (it will be erased), then click Look again. "
                                  "Read-only Mode keeps the SD card safe, so the videos and history need it.",
                                  "warn"), True, True, 0)
            again = Gtk.Button()
            again.get_style_context().add_class("choose")
            again.set_valign(Gtk.Align.CENTER)
            again.add(ui_icons.IconLabel("Look again", "choose", markup=_bold("Look again", "semibold")))
            again.connect("clicked", lambda *_: self.refresh_drives())
            row.pack_start(again, False, False, 0)
            box.pack_start(row, False, False, 0)
        if self.drive not in [dev for dev, _t in options]:
            self.drive, self.erase_confirmed = (options[0][0] if options else None), False
        for dev, text in options:
            rb = Gtk.RadioButton.new_with_label_from_widget(group, text)
            group = group or rb
            rb.set_active(dev == self.drive)
            rb.connect("toggled", lambda b, dev=dev: self.choose_drive(dev) if b.get_active() else None)
            self.drive_buttons[dev] = rb
            box.pack_start(rb, False, False, 0)
        self.erase_ok = Gtk.CheckButton.new_with_label("I understand everything on the chosen drive will be erased")
        self.erase_ok.set_active(self.erase_confirmed)
        self.erase_ok.connect("toggled", lambda b: setattr(self, "erase_confirmed", b.get_active()))
        if any(dev for dev, _t in options):  # only when a drive could be erased
            box.pack_start(self.erase_ok, False, False, 0)
        return box

    def choose_drive(self, dev):
        if dev != self.drive:
            self.drive = dev
            self.erase_confirmed = False
            self.erase_ok.set_active(False)

    def forget_one_time_choices(self):
        """After a save: the drive is erased and the pictures are reset once, never again on the next save."""
        self.files.clear()
        self.drive, self.erase_confirmed, self.drive_options = None, False, None
        self.reset_pictures = False
        self.original_base = self.values.get("base") or "default"
        self.original_values = dict(self.values)
        self.start_choice = self.applied_choice = CURRENT

    def refresh_drives(self):
        raise NotImplementedError

    def drive_problem(self):
        if not getattr(self, "drive_options", None):
            return "Plug in a USB drive for the videos, then click Look again."
        if self.drive and not self.erase_confirmed:
            return "Tick the box to confirm the drive may be erased, or choose to keep the current drive."
        return None

    def start_box(self, live=False):
        """Where to start from: a packaged profile (LOOP's standard settings or an organization's) or what the display
        has now. A profile replaces the organization details, names and colors; pictures added earlier can be removed
        so the profile's own are used. live: apply as soon as a choice is clicked (Settings)."""
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        box.pack_start(_label("Start from", "field-label", weight="semibold"), False, False, 0)
        group, self.base_buttons = None, {}
        for name in [*S.packaged_profiles(), CURRENT]:
            if name == CURRENT:
                text = "Current settings"
            elif name == "default":
                text = "LOOP standard settings (Default)"
            else:
                text = f"{S.base_config(name)['identity'].get('organization') or name}  ({name})"
            rb = Gtk.RadioButton.new_with_label_from_widget(group, text)
            rb.get_child().set_line_wrap(True)
            rb.get_child().set_max_width_chars(70)
            group = group or rb
            self.base_buttons[name] = rb
            box.pack_start(rb, False, False, 0)
            if PROFILE_NOTES.get(name):
                note = _label(PROFILE_NOTES[name], "field-help")
                note.set_margin_start(28)
                box.pack_start(note, False, False, 0)
        self.base_buttons.get(self.start_choice, self.base_buttons[CURRENT]).set_active(True)
        self.reset_check = Gtk.CheckButton.new_with_label(
            "Also use this profile's pictures (removes the logo, icon and idle pictures added earlier)")
        self.reset_check.set_margin_top(8)
        self.reset_check.set_no_show_all(True)
        box.pack_start(self.reset_check, False, False, 0)

        def show_reset():
            show = self.start_choice != CURRENT and bool(S.own_pictures())
            self.reset_check.set_visible(show)
            self.reset_check.set_active(show and (self.reset_pictures or self.start_choice != self.original_base))

        def toggled(_rb):
            self.start_choice = next((n for n, b in self.base_buttons.items() if b.get_active()), CURRENT)
            show_reset()
            if live:
                self.apply_base(self.start_choice)
        show_reset()
        for rb in self.base_buttons.values():
            rb.connect("toggled", toggled)
        if live:
            self.reset_check.connect("toggled", lambda *_: self.apply_base(self.start_choice))
        return box

    def apply_base(self, chosen):
        if chosen != self.applied_choice:
            keep = chosen == CURRENT
            ref = None if keep else S.base_config(chosen)  # the new starting point's identity, names and colors
            for key, _pg, kind, _l, _h, where, _o in S.FIELDS:
                if where == "profile":
                    self.values[key] = self.original_values.get(key) if keep else S._get(ref, key)
            self.values["base"] = (self.original_values.get("base") or "default") if keep else chosen
            self.applied_choice = chosen
        self.reset_pictures = bool(chosen != CURRENT and self.reset_check.get_visible()
                                   and self.reset_check.get_active())

    def summary(self):
        """The settings as text for the Review page."""
        rows = [("Starting point", f"{self.values.get('base') or 'default'} profile")]
        for key, _pg, kind, label, _h, _w, _o in S.FIELDS:
            if kind == "image":
                val = os.path.basename(self.files[key]) if self.files.get(key) else "(unchanged)"
            elif kind == "rotate":
                val = dict(S.ROTATE_CHOICES).get(self.values.get(key), "?")
            elif kind == "toggle":
                val = "On" if self.values.get(key) else "Off"
            elif kind == "time":
                val = S.time_label(self.values.get(key) or "03:00")
            elif kind == "day":
                val = dict(S.DAY_CHOICES).get(self.values.get(key), "?")
            else:
                val = self.values.get(key)
                val = "(none)" if val in (None, "") else str(val)
            rows.append((label, val))
        if self.drive:
            rows.append(("Data drive", f"ERASE {self.drive} and use it for videos and history"))
        width = max(len(k) for k, _v in rows) + 3
        lines = []
        for k, v in rows:  # long values (a library link) wrap under their column, never widening the window
            parts = textwrap.wrap(v, SUMMARY_VALUE_CHARS, break_long_words=True, break_on_hyphens=False) or [""]
            lines.append(f"{k + ':':<{width}}{parts[0]}")
            lines += [" " * width + part for part in parts[1:]]
        return "\n".join(lines)

    def warnings(self):
        rot = self.values.get("display.rotate")
        src = loop_profile.idle_source(rot) or ""
        if rot in (90, 270) and not self.files.get("file.idle_portrait") and \
                not os.path.basename(src).startswith("idle-screen-portrait."):
            return ("This TV is on its side but there is no idle screen made for it, so the landscape one "
                    "is shown turned, with bars. Add a 1080 x 1920 picture or video on the Media page.")
        return None


# ================================================================ setup wizard
class SetupWizard(SettingsBase):
    auto_close = False  # its way out is "Quit without saving"
    help_return = "LOOP Setup"  # what Help's return button names

    def __init__(self):
        super().__init__(None, "LOOP Setup", "Set up this display, step by step.")
        self.connect("destroy", Gtk.main_quit)  # stays above the video, like Staff Display Tools
        import staff_tools
        version = staff_tools.version_link(self, self.open_release_notes)
        version.set_valign(Gtk.Align.START)
        self.head.pack_end(version, False, False, 0)
        self.notes_win = None
        self.about_win = self.help_win = None
        self.step = 0
        self.reached = 0  # the furthest step reached through Next: every step up to it is complete
        if not loop_profile._read("profile.json"):  # nothing chosen yet: start from LOOP's standard settings
            self.start_choice = "default"
        self.show_step()

    def show_current(self):
        self.show_step()

    def step_pill(self, i, name, active):
        """A clickable step. Steps up to the furthest one reached can be opened; later ones are muted and
        ignore clicks, so a step opens only once the one before it is complete."""
        pill = Gtk.Button()
        pill.set_relief(Gtk.ReliefStyle.NONE)
        ctx = pill.get_style_context()
        ctx.add_class("step")
        done = active is not None and active >= len(WIZARD_STEPS)  # set up: nothing left to go back to
        open_ = not done and i <= self.reached and i != active
        if active is not None and i < active:
            ctx.add_class("step-done")
        elif i == active:
            ctx.add_class("step-active")
        if not open_ and i != active:
            ctx.add_class("step-muted")
            pill.set_tooltip_text("Complete the steps before this one first.")
        pill.add(ui_icons.IconLabel(name, size="pill"))
        pill.connect("clicked", lambda *_a: self.goto_step(i) if open_ else None)
        return pill

    def goto_step(self, i):
        if self.busy or i == self.step or i > self.reached:
            return
        if self.step in PAGE_OF_STEP and i > self.step:  # going forward: this page must be complete first
            page = PAGE_OF_STEP[self.step]
            mine, _all = self.page_errors(page)
            if page == "display" and self.drive_problem():
                mine["drive"] = self.drive_problem()
            if mine:
                return self.unbusy(next(iter(mine.values())))
        elif self.form is not None:
            self.form.read()
        self.step = i
        self.show_step()

    def page(self, *args, **kwargs):
        """Every page: "Quit without saving" leftmost of the buttons (until it is saved), and Help and About at the
        bottom left, as in Staff Display Tools, so people can read about LOOP before setting it up."""
        buttons = list(kwargs.get("buttons", ()))
        if not any(b[0] == "Close" for b in buttons):
            buttons.insert(0, ("Quit without saving", self.destroy, "ghost", ""))  # full screen has no title bar
        super().page(*args, **dict(kwargs, buttons=buttons))
        self.set_arrows(shown=False)
        links = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=18)
        links.set_valign(Gtk.Align.CENTER)
        for text, fn in (("Help", self.open_help), ("About", self.open_about)):
            b = Gtk.Button()
            b.get_style_context().add_class("about-link")
            b.set_relief(Gtk.ReliefStyle.NONE)
            b.add(ui_icons.IconLabel(text, "about-link", markup=_bold(text, "semibold")))
            b.connect("clicked", lambda *_a, fn=fn: fn())
            links.pack_start(b, False, False, 0)
        self.foot.pack_start(links, False, False, 0)
        self.foot.reorder_child(links, 0)
        links.show_all()

    def open_help(self):
        if self.help_win is not None:
            return self.help_win.present()
        import staff_help
        self.help_win = staff_help.HelpWindow(self)
        self.help_win.connect("destroy", lambda *_: setattr(self, "help_win", None))

    def open_release_notes(self):
        if self.notes_win is not None:
            return self.notes_win.present()
        import staff_help
        self.notes_win = staff_help.ReleaseNotesWindow(self)
        self.notes_win.connect("destroy", lambda *_: setattr(self, "notes_win", None))

    def open_about(self):
        if self.about_win is not None:
            return self.about_win.present()
        import staff_tools
        self.about_win = staff_tools.AboutWindow(self)
        self.about_win.connect("destroy", lambda *_: setattr(self, "about_win", None))

    def show_step(self):
        self.reached = max(self.reached, self.step)
        self.form = None if self.step in (0, REVIEW) else self.form
        if self.step == 0:
            return self.p_start()
        if self.step == REVIEW:
            return self.p_review()
        page = PAGE_OF_STEP[self.step]
        title, intro = next((t, i) for p, t, i in S.PAGES if p == page)
        self.form = None
        extra = self.form_for(page)
        if page == "display":
            extra.pack_start(self.drive_picker(), False, False, 0)
        self.page(title, intro, WIZARD_STEPS, self.step, extra=extra)
        self.set_arrows(self.back, self.next)

    def p_start(self):
        box = self.start_box()
        self.page("Set up this display",
                  "LOOP plays your videos on a loop, by themselves, and gives staff simple controls. These steps "
                  "collect your organization's details, the link to your video library, how this TV is mounted, "
                  "and your logos and colors. You can change any of them later in Staff Display Tools > Settings.",
                  WIZARD_STEPS, 0, extra=box)
        self.set_arrows(self.back_home, self.start, label="Back to Home")

    def start(self):
        self.apply_base(next((n for n, b in self.base_buttons.items() if b.get_active()), CURRENT))
        self.step = 1
        self.show_step()

    def next(self):
        page = PAGE_OF_STEP[self.step]
        mine, _all = self.page_errors(page)
        if page == "display" and self.drive_problem():
            mine["drive"] = self.drive_problem()
        if mine:
            self.unbusy(next(iter(mine.values())))
            return
        self.step += 1
        self.show_step()

    def back(self):
        if self.form is not None:
            self.form.read()
        self.step -= 1
        self.show_step()

    def refresh_drives(self):
        if self.form is not None:
            self.form.read()
        self.show_step()

    def goto_field(self, key, errors):
        page = S.FIELD[key][1]
        self.step = next(s for s, p in PAGE_OF_STEP.items() if p == page)
        self.show_step()
        self.form.show_errors({k: v for k, v in errors.items() if S.FIELD[k][1] == page})
        self.say("Please fix the highlighted setting.")

    def p_review(self):
        panel = Gtk.ScrolledWindow()  # the button row must stay in view at 720p
        panel.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)  # never wider than the window
        panel.get_style_context().add_class("report-scroll")
        panel.set_size_request(-1, 340)  # design pixels; leaves room for the warnings at 720p
        panel.add(_label(self.summary(), "panel-text", wrap=False))
        rw = loop_state.ro_now()
        self.page("Review and save", "Check your settings, then save. Saving asks for the administrator password, "
                  "then sets up the display (about a minute; making the idle video takes the longest, and a long "
                  "idle video of your own takes several minutes).",
                  WIZARD_STEPS, REVIEW, extra=panel, warn=self.warnings(),
                  danger=("Read-only Mode is on, so settings can't be saved. Turn it off first (Staff Display "
                          "Tools > Update Software)." if rw else None),
                  buttons=[("Save and set up", lambda: self.save(self.p_done), "primary", "Setting up…")])
        self.set_arrows(self.back)

    def p_done(self, out):
        self.page("This display is set up",
                  "Videos, downloads, the display's state and Performance history are kept on the USB data drive. "
                  "Use Get a new video in Staff Display Tools to add the first video from your library. "
                  "Next, open Setup & Burn-in and start the burn-in test: it switches the display to Read-only "
                  "Mode, which protects the SD card, and going live keeps it there.",
                  WIZARD_STEPS, REVIEW + 1, buttons=[("Close", self.destroy, "primary", "")])


# ================================================================ Settings (in Staff Display Tools)
class SettingsWindow(SettingsBase):
    auto_close = False

    def __init__(self, parent):
        super().__init__(parent, "Settings", "Change your organization's details, pictures and colors.")
        self.page_id = "start"
        self.show_current()
        GLib.timeout_add(300, self.update_save)

    def show_current(self):
        if loop_state.ro_now():
            return self.p_readonly()
        self.show_page(self.page_id)

    def tabs(self):
        """The pages, drawn like LOOP Setup's steps; every one can be clicked."""
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        for pid, title, _intro in SETTINGS_PAGES:
            b = Gtk.Button()
            b.set_relief(Gtk.ReliefStyle.NONE)
            b.get_style_context().add_class("step")
            if pid == self.page_id:
                b.get_style_context().add_class("step-active")
            b.add(ui_icons.IconLabel(title, size="pill"))
            b.connect("clicked", lambda _b, pid=pid: self.switch(pid))
            row.pack_start(b, False, False, 0)
        return row

    def turn(self, by):
        """The side arrows: the page before or after this one."""
        ids = [p[0] for p in SETTINGS_PAGES]
        self.switch(ids[max(0, min(len(ids) - 1, ids.index(self.page_id) + by))])

    def page(self, *args, **kwargs):
        super().page(*args, **kwargs)
        self.set_arrows(shown=False)

    def update_save(self):
        """Save settings stays muted until something has changed; the way out says "Quit without saving" only
        while there is something to lose, and "Quit settings" otherwise (on opening, and after saving)."""
        if self.token < 0:  # closed
            return False
        if not self.busy:
            changed = self.dirty()
            quit_text = "Quit without saving" if changed else "Quit settings"
            for b in self.foot.get_children():
                text_ = getattr(b, "orig_text", "")
                if text_ == "Save settings":
                    b.set_sensitive(changed)
                elif text_ in ("Quit without saving", "Quit settings") and text_ != quit_text:
                    b.remove(b.get_child())
                    b.add(ui_icons.IconLabel(quit_text, markup=_bold(quit_text)))
                    b.orig_text = quit_text
                    b.show_all()
        return True

    def unbusy(self, message):
        super().unbusy(message)
        self.update_save()

    def switch(self, pid):
        if self.busy:
            return
        if self.form is not None:
            self.form.read()
        self.page_id = pid
        self.show_page(pid)

    def show_page(self, pid, msg=""):
        title, intro = next((t, i) for p, t, i in SETTINGS_PAGES if p == pid)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        if self.form is not None:
            self.form.read()
            self.form = None
        if pid == "start":
            box.pack_start(_label(intro, "step-body"), False, False, 0)
            box.pack_start(self.start_box(live=True), False, False, 0)
            wiz = Gtk.Button()
            wiz.get_style_context().add_class("choose")
            wiz.set_halign(Gtk.Align.START)
            wiz.set_margin_top(10)
            wiz.add(ui_icons.IconLabel("Open LOOP Setup (step by step)", "choose",
                                       markup=_bold("Open LOOP Setup (step by step)", "semibold")))
            wiz.connect("clicked", lambda *_: self.open_wizard())
            box.pack_start(wiz, False, False, 0)
        else:
            box.pack_start(self.form_for(pid), False, False, 0)
            if pid == "display":
                box.pack_start(self.drive_picker(), False, False, 0)
        self.page(title, "", extra=box, warn=self.warnings() if pid in ("display", "pictures") else None,
                  buttons=[("Quit without saving", self.destroy, "ghost", ""),
                           ("Save settings", lambda: self.save(self.saved), "primary", "Saving…")], msg=msg)
        self.steps.pack_start(self.tabs(), False, False, 0)  # the page tabs stay in view, like the wizard's steps
        self.steps.show_all()
        ids = [p[0] for p in SETTINGS_PAGES]
        at = ids.index(pid)
        self.set_arrows((lambda: self.turn(-1)) if at else self.back_home,
                        (lambda: self.turn(1)) if at < len(ids) - 1 else None,
                        label="" if at else "Back to Home")
        self.update_save()

    def refresh_drives(self):
        self.show_page("display")

    def open_wizard(self):
        """The whole setup, step by step, from the Start step (its Save replaces these settings)."""
        subprocess.Popen(["loop-setup-wizard"], start_new_session=True, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
        self.destroy()

    def goto_field(self, key, errors):
        self.page_id = S.FIELD[key][1]
        self.show_page(self.page_id, "Please fix the highlighted setting.")
        self.form.show_errors({k: v for k, v in errors.items() if S.FIELD[k][1] == self.page_id})

    def saved(self, out):
        self.form = None  # its values are saved; reading it again would bring back the chosen files
        self.forget_one_time_choices()
        self.show_page(self.page_id, "Settings saved. Staff Display Tools shows them the next time it opens.")

    def p_readonly(self):
        self.page("Settings need Read/write Mode",
                  "Like software updates, settings can only be saved while Read-only Mode is off; otherwise they "
                  "would be lost at the next restart. Update Software turns it off (one restart), lets you change "
                  "settings, and turns it back on.",
                  buttons=[("Close", self.destroy, "ghost", ""),
                           ("Open Update Software", self.to_update, "primary", "Opening…")])

    def to_update(self):
        parent = self.get_transient_for()
        self.destroy()
        if parent is not None and hasattr(parent, "open_admin"):
            parent.open_admin("update")


def load_css():
    import staff_help
    import staff_tools
    css = staff_tools.CSS + staff_admin.ADMIN_CSS + staff_help.HELP_CSS + SETTINGS_CSS
    provider = Gtk.CssProvider()
    provider.load_from_data(ui_screen.scale_css(loop_profile.themed_css(css)))
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_USER)


def wizard_main():
    """loop-setup-wizard [--if-needed]: --if-needed (the login autostart) does nothing once a display is set up."""
    if "--if-needed" in sys.argv and os.path.isfile("/etc/loop/site.json"):
        return 0
    if "--if-needed" in sys.argv and (os.environ.get("USER") == "rpi-first-boot-wizard" or
                                      subprocess.run(["pgrep", "-x", "piwiz"], capture_output=True).returncode == 0):
        return 0  # Raspberry Pi OS's own first-boot setup is running; LOOP Setup waits for the real user's login
    # While the wizard is open the player waits (display_player.py), so saving, which restarts the player,
    # never puts the fullscreen video over the wizard. Only one wizard at a time.
    lock = os.path.join(runtime_dir(), WIZARD_LOCK)
    if loop_state.lock_alive(lock, "settings_ui"):
        return 0  # already open
    with open(lock, "w") as f:
        f.write(str(os.getpid()))
    try:
        import staff_tools
        staff_tools.set_app_identity("loop-setup-wizard")
        load_css()
        wizard = SetupWizard()
        if os.path.isfile("/etc/loop/site.json"):  # set up already: left alone, it closes so the video returns
            ui_screen.close_when_idle(wizard.destroy, busy=lambda: wizard.busy)
        Gtk.main()
    finally:
        try:
            os.remove(lock)
        except OSError:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(wizard_main())
