#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Matt Geiger, Temple Consulting, LLC.
"""Help for Staff Display Tools, after the Help pages in LOTTO.

Guides are numbered Markdown files in help/ next to this script (01-getting-started.md, ...),
with screenshots in help/images. The Help window opens on an index of guide cards (title, the
guide's first paragraph as its description, and a chevron). A guide opens in the same window
with "All guides" and "Guide N of M" at the top, the article with a contents list beside it,
and Previous / Next at the bottom. A search bar stays at the top middle. The index and the last
guide have the button back to where Help was opened. Mouse-only: everything is a button;
searching is the one extra that needs typing, and nothing is only reachable through it.

Markdown subset: "# title", "## heading", "### heading", paragraphs, "- " bullets, "1. " steps,
"![alt](images/file.png)" (skipped if the file is missing), **bold**, `code`, and
[text](NN-guide.md) links to other guides, and {{dotted.key}} placeholders filled from the profile.
"""
import html
import os
import re

from gi.repository import GdkPixbuf, GLib, Gtk

import loop_profile
import ui_icons
import ui_modal
import ui_screen

HELP_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "help")
IMAGE_MAX_W = 600

HELP_CSS = b"""
label.help-h1 { font-size: 24pt; color: @text@; }
label.help-lead { font-size: 12pt; color: @text_muted@; }
label.help-h2 { font-size: 16pt; color: @text@; }
label.help-h3 { font-size: 13pt; color: @text@; }
label.help-p { font-size: 12pt; color: @text_body@; }
label.help-num { font-size: 12pt; color: @link@; }
label.help-meta { font-size: 11pt; color: @text_muted@; }
label.help-toc-title { font-size: 11pt; letter-spacing: 2px; color: @text_muted@; }
label.help-caption { font-size: 11pt; color: @text_muted@; }
button.help-card {
  background-color: transparent;
  background-image: linear-gradient(to top, @card_bottom@, @surface@);
  border: 1px solid alpha(@border@, 0.85);
  border-radius: 16px;
  box-shadow: 1px 3px 10px 0 alpha(@link@, 0.20);
  padding: 14px 18px;
}
button.help-card:hover { border-color: @border_hover@; background-image: linear-gradient(to top, @card_hover_bottom@, @card_hover_top@); }
label.help-card-title { font-size: 14pt; color: @text@; }
label.help-card-desc { font-size: 11pt; color: @text_muted@; }
label.help-chevron { font-size: 16pt; color: @text_muted@; }
button.help-toc, button.help-back, button.help-link { background: none; border: none; box-shadow: none; padding: 4px 8px; }
button.help-toc label { font-size: 11pt; color: @text_muted@; }
button.help-toc:hover label, button.help-back:hover label, button.help-link:hover label { color: @link@; }
button.help-back label { font-size: 11pt; color: @text@; }
button.help-back image.lucide, button.help-nav image.lucide { color: @text_body@; }
button.help-back:hover image.lucide, button.help-nav:hover image.lucide { color: @link@; }
button.help-link label { font-size: 12pt; color: @link@; }
button.help-nav {
  background-image: linear-gradient(to top, @card_bottom@, @surface@);
  border: 1px solid alpha(@border@, 0.85);
  border-radius: 14px;
  padding: 10px 16px;
}
button.help-nav:hover { border-color: @border_hover@; }
image.help-shot { border: 1px solid alpha(@border@, 0.85); }
button.help-toc, button.help-back, button.help-link { min-height: 24px; min-width: 24px; }  /* WCAG 2.2 target size */
box.help-search {
  background-color: @surface@; border: 1px solid alpha(@border@, 0.85); border-radius: 999px; padding: 3px 14px;
}
box.help-search entry { background: none; border: none; box-shadow: none; padding: 0 4px; color: @text@; font-size: 12pt; }
box.help-search image.lucide { color: @text_muted@; }
button.help-clear { background: none; border: none; box-shadow: none; padding: 0 4px; min-height: 24px; min-width: 24px; }
button.help-clear label { font-size: 11pt; color: @text_muted@; }
button.help-clear image.lucide { color: @text_muted@; }
button.help-clear:hover label, button.help-clear:hover image.lucide { color: @link@; }
window.staff.help { background-image: none; background-color: @bg_mid@; }  /* flat, so the fade matches exactly */
box.help-fade { background-image: linear-gradient(to bottom, alpha(@bg_mid@, 0), @bg_mid@); }
"""


def inline(text):
    """Markdown inline -> Pango markup: **bold**, `code`, and plain link text."""
    t = GLib.markup_escape_text(text)
    t = re.sub(r"\*\*(.+?)\*\*", r'<span weight="bold">\1</span>', t)
    t = re.sub(r"`(.+?)`", r'<span font_family="monospace">\1</span>', t)
    t = re.sub(r"\[(.+?)\]\((.+?)\)", r"\1", t)
    return t


def highlight(markup, words):
    """Pango markup with every searched word marked, so it is clear why a result came up."""
    if not words:
        return markup
    colors = loop_profile.load()["theme"]
    mark = re.compile("|".join(re.escape(w) for w in sorted(words, key=len, reverse=True)), re.I)
    out = []
    for part in re.split(r"(<[^>]*>)", markup):
        if part.startswith("<"):
            out.append(part)
            continue
        text, done, at = html.unescape(part), [], 0
        for m in mark.finditer(text):
            done.append(html.escape(text[at:m.start()], quote=False))
            done.append(f'<span background="{colors["accent"]}" foreground="{colors["on_accent"]}">'
                        f'{html.escape(m.group(0), quote=False)}</span>')
            at = m.end()
        done.append(html.escape(text[at:], quote=False))
        out.append("".join(done))
    return "".join(out)


def load_guides(folder=HELP_DIR):
    """[{slug, title, description, blocks}] in file-name order."""
    guides = []
    try:
        names = sorted(n for n in os.listdir(folder) if re.match(r"\d\d-.+\.md$", n))
    except OSError:
        return guides
    for name in names:
        with open(os.path.join(folder, name), encoding="utf-8") as f:
            blocks = parse(loop_profile.fill(f.read()))
        title = next((b[1] for b in blocks if b[0] == "h1"), name)
        desc = next((b[1] for b in blocks if b[0] == "p"), "")
        guides.append({"slug": name, "title": title, "description": desc, "blocks": blocks})
    return guides


def parse(md):
    """Markdown -> [(kind, text, extra)]: h1/h2/h3/p/ul/ol/img."""
    blocks, para = [], []

    def flush():
        if para:
            blocks.append(("p", " ".join(para), None))
            para.clear()

    for raw in md.splitlines():
        line = raw.rstrip()
        m_img = re.match(r"!\[(.*?)\]\((.+?)\)$", line.strip())
        m_ol = re.match(r"(\d+)\.\s+(.*)", line)
        if not line.strip():
            flush()
        elif line.startswith("#"):
            flush()
            level = len(line) - len(line.lstrip("#"))
            blocks.append((f"h{min(level, 3)}", line.lstrip("#").strip(), None))
        elif m_img:
            flush()
            blocks.append(("img", m_img.group(1), m_img.group(2)))
        elif line.startswith("- "):
            flush()
            blocks.append(("ul", line[2:].strip(), None))
        elif m_ol:
            flush()
            blocks.append(("ol", m_ol.group(2).strip(), m_ol.group(1)))
        elif blocks and blocks[-1][0] in ("ul", "ol") and raw.startswith("  ") and not para:
            k, t, x = blocks[-1]
            blocks[-1] = (k, f"{t} {line.strip()}", x)
        else:
            para.append(line.strip())
    flush()
    return blocks


def plain(text):
    """Markdown inline -> the words only."""
    return re.sub(r"\[(.+?)\]\((.+?)\)", r"\1", text).replace("**", "").replace("`", "")


def search(guides, query):
    """[(guide index, section heading or None, line)] for every section holding all the words, in guide order."""
    words = query.lower().split()
    if not words:
        return []
    found = []
    for i, g in enumerate(guides):
        sections = [(None, [])]
        for kind, text, _extra in g["blocks"]:
            if kind == "h2":
                sections.append((plain(text), []))
            elif kind != "h1":
                sections[-1][1].append(plain(text))
        for heading, lines in sections:
            everything = " ".join([plain(g["title"]), heading or "", *lines]).lower()
            if all(w in everything for w in words):
                line = next((t for t in lines if any(w in t.lower() for w in words)), lines[0] if lines else "")
                at = min((line.lower().find(w) for w in words if w in line.lower()), default=0)
                start = max(0, line.rfind(" ", 0, max(0, at - 50)) + 1) if at > 60 else 0
                end = len(line) if len(line) <= start + 150 else line.rfind(" ", start, start + 150)
                cut = line[start:end]
                found.append((i, heading, ("… " if start else "") + cut + (" …" if end < len(line) else "")))
    return found


def _faded(sw):
    """A scroll area whose bottom fifth fades out while there is more below, so it is clear the page scrolls."""
    overlay = Gtk.Overlay()
    overlay.add(sw)
    fade = Gtk.Box()
    fade.get_style_context().add_class("help-fade")
    fade.set_valign(Gtk.Align.END)
    fade.set_margin_end(16)  # leave the scroll bar clear
    fade.set_no_show_all(True)
    fade._loop_scaled = True
    overlay.add_overlay(fade)
    overlay.set_overlay_pass_through(fade, True)  # clicks and the wheel go to the page underneath
    adj = sw.get_vadjustment()

    def update():
        height = int(adj.get_page_size() * 0.2)
        if height > 0 and fade.get_size_request()[1] != height:
            fade.set_size_request(-1, height)
        fade.set_visible(adj.get_value() + adj.get_page_size() < adj.get_upper() - 2)
        return False
    adj.connect("value-changed", lambda *_: update())
    adj.connect("changed", lambda *_: GLib.idle_add(update))  # not while GTK is still laying out
    return overlay


def _label(markup, cls, xalign=0.0, wrap=True, width=None):
    lb = Gtk.Label(xalign=xalign)
    lb.set_markup(markup)
    lb.get_style_context().add_class(cls)
    lb.set_line_wrap(wrap)
    if width:
        lb.set_max_width_chars(width)
    return lb


def _flat(cls, child, on_click):
    b = Gtk.Button()
    b.get_style_context().add_class(cls)
    b.set_relief(Gtk.ReliefStyle.NONE)
    b.add(child)
    b.connect("clicked", lambda *_: on_click())
    return b


class HelpWindow(Gtk.Window):
    def __init__(self, parent, title="Help"):
        super().__init__(title=title)
        self.get_style_context().add_class("staff")
        self.get_style_context().add_class("help")
        self.set_transient_for(parent)
        ui_screen.fill(self)
        where = getattr(parent, "help_return", None)
        self.return_text = "Return to " + (where if isinstance(where, str) else "Staff Display Tools")
        self.guides = load_guides()
        self.view = None  # the index (None) or the number of the guide being read; search returns to it
        self.in_results = False
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        for side, px in (("top", 20), ("bottom", 20), ("start", 28), ("end", 28)):
            getattr(outer, f"set_margin_{side}")(px)
        self.add(outer)
        outer.pack_start(self._search_row(), False, False, 0)  # stays while the page below changes
        self.outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        outer.pack_start(self.outer, True, True, 0)
        self.show_index()

    def _search_row(self):
        """"All guides" (in a guide) on the left, the search bar in the middle, "Guide N of M" on the right."""
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.back_btn = _flat("help-back", ui_icons.IconLabel("All guides", "help-p", icon=ui_icons.ICONS["Previous"],
                                                              markup='<span weight="semibold">All guides</span>'),
                              self.show_index)
        self.back_btn.set_no_show_all(True)
        self.back_btn.get_child().show_all()
        row.pack_start(self.back_btn, False, False, 0)
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        box.get_style_context().add_class("help-search")
        box.set_size_request(520, -1)
        box.pack_start(ui_icons.Icon(ui_icons.ICONS["Search help"], "button"), False, False, 0)
        self.query = Gtk.Entry()
        self.query.set_placeholder_text("Search help")
        self.query.connect("changed", lambda *_: self.on_query())
        self.query.connect("button-release-event", lambda *_: self.reopen_results())
        box.pack_start(self.query, True, True, 0)
        self.clear_btn = _flat("help-clear", ui_icons.IconLabel("Clear search", "help-meta"),
                               lambda: self.query.set_text(""))
        self.clear_btn.set_no_show_all(True)
        self.clear_btn.get_child().show_all()
        box.pack_start(self.clear_btn, False, False, 0)
        row.set_center_widget(box)
        self.meta = _label("", "help-meta", xalign=1.0, wrap=False)
        row.pack_end(self.meta, False, False, 0)
        return row

    def _rest_focus(self):
        """No button looks selected on a new page, and the search bar keeps its hint until clicked. While someone
        is typing there, the cursor stays: erasing the old word redraws the page under it."""
        if self.get_focus() != self.query:
            self.set_focus(None)

    def _clear(self):
        for c in self.outer.get_children():
            c.destroy()

    def _return_button(self):
        b = Gtk.Button()
        b.get_style_context().add_class("pill")
        b.add(ui_icons.IconLabel(self.return_text,
                                 markup=f'<span weight="bold">{GLib.markup_escape_text(self.return_text)}</span>'))
        b.set_valign(Gtk.Align.END)
        b.connect("clicked", lambda *_: self.destroy())
        return b

    def _return_row(self):
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        row.set_margin_top(14)
        row.pack_end(self._return_button(), False, False, 0)
        self.outer.pack_end(row, False, False, 0)

    def _header(self, back, meta):
        self.back_btn.set_visible(back)
        self.meta.set_text(meta)

    def on_query(self):
        text = self.query.get_text().strip()
        self.clear_btn.set_visible(bool(text))
        if text:
            self.show_results(text)
        elif self.view is None:
            self.show_index()
        else:
            self.show_guide(self.view)

    def words(self):
        """The searched words: marked in results and guides until the search changes."""
        return str(self.query.get_text()).lower().split()

    def mark(self, text):
        return highlight(inline(text), self.words())

    def reopen_results(self):
        """Clicking the search bar again brings the results back, with the same words."""
        if self.words() and not self.in_results:
            self.show_results(self.query.get_text().strip())
        return False  # the click still places the cursor

    # --- search results
    def show_results(self, text):
        self._clear()
        self.in_results = True
        self._header(False, "")
        found = search(self.guides, text)
        count = f"{len(found)} result{'s' if len(found) != 1 else ''}" if found else "Nothing found"
        head = _label(f'<span weight="semibold">{count} for “{GLib.markup_escape_text(text)}”</span>', "help-h2")
        head.set_margin_top(14)
        self.outer.pack_start(head, False, False, 0)
        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sw.set_margin_top(10)
        rows = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        rows.set_margin_end(12)
        sw.add(rows)
        for i, heading, line in found:
            title = plain(self.guides[i]["title"]) + (f"  ›  {heading}" if heading else "")
            body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            name = highlight(GLib.markup_escape_text(title), self.words())
            body.pack_start(_label(f'<span weight="semibold">{name}</span>', "help-card-title"), False, False, 0)
            body.pack_start(_label(highlight(GLib.markup_escape_text(line), self.words()), "help-card-desc",
                                   width=100), False, False, 0)
            rows.pack_start(_flat("help-card", body, lambda i=i, h=heading: self.open_result(i, h)), False, False, 0)
        self.outer.pack_start(_faded(sw), True, True, 0)
        self._return_row()
        self.show_all()
        ui_screen.scale_tree(self.outer)

    def open_result(self, i, heading):
        self.jump_to = heading
        self.show_guide(i)  # the search stays in the bar, so its words stay marked

    # --- index of guides (LOTTO /help)
    def show_index(self):
        self.view = None
        self.in_results = False
        self._clear()
        self._header(False, "")
        head = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        head.set_margin_top(10)
        head.pack_start(_label('<span weight="semibold">Help</span>', "help-h1"), False, False, 0)
        head.pack_start(_label("Short guides for changing the video, keeping the displays running, and "
                               "updates and setup.", "help-lead", width=90), False, False, 0)
        self.outer.pack_start(head, False, False, 0)
        if not self.guides:
            self.outer.pack_start(_label("The help guides are not installed on this display.", "help-p"),
                                  False, False, 20)
        grid = Gtk.Grid(column_spacing=16, row_spacing=16, column_homogeneous=True)
        grid.set_margin_top(20)
        self._rest_focus()
        for i, g in enumerate(self.guides):
            body = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            text.pack_start(_label(f'<span weight="semibold">{self.mark(g["title"])}</span>', "help-card-title"),
                            False, False, 0)
            text.pack_start(_label(self.mark(g["description"]), "help-card-desc", width=40), False, False, 0)
            body.pack_start(text, True, True, 0)
            chev = _label("›", "help-chevron", wrap=False)
            chev.set_valign(Gtk.Align.START)
            body.pack_end(chev, False, False, 0)
            card = _flat("help-card", body, lambda i=i: self.show_guide(i))
            grid.attach(card, i % 2, i // 2, 1, 1)
        self.outer.pack_start(grid, False, False, 0)
        self._return_row()
        self.show_all()
        ui_screen.fit(self, body=grid)  # only the guide cards scroll; the button stays

    # --- one guide (LOTTO /help/[slug])
    def show_guide(self, i):
        g = self.guides[i]
        self.view = i
        self.in_results = False
        heading, self.jump_to = getattr(self, "jump_to", None), None
        self._clear()
        self._header(True, f"Guide {i + 1} of {len(self.guides)}")
        cols = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=24)
        cols.set_margin_top(8)
        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        article = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        article.set_margin_end(12)
        sw.add(article)
        cols.pack_start(_faded(sw), True, True, 0)
        toc = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        toc.set_size_request(220, -1)
        toc.pack_start(_label('<span weight="semibold">ON THIS PAGE</span>', "help-toc-title"), False, False, 6)
        cols.pack_end(toc, False, False, 0)
        self.outer.pack_start(cols, True, True, 0)

        for kind, text, extra in g["blocks"]:
            if kind == "h1":
                article.pack_start(_label(f'<span weight="semibold">{self.mark(text)}</span>', "help-h1"),
                                   False, False, 0)
            elif kind in ("h2", "h3"):
                h = _label(f'<span weight="semibold">{self.mark(text)}</span>', f"help-{kind}")
                h.set_margin_top(14 if kind == "h2" else 8)
                article.pack_start(h, False, False, 0)
                if heading and plain(text) == heading:
                    GLib.timeout_add(350, lambda h=h, sw=sw, a=article: (self._jump(sw, a, h), False)[1])
                if kind == "h2":
                    toc.pack_start(_flat("help-toc", _label(inline(text), "help-p", width=26),
                                         lambda h=h, sw=sw, a=article: self._jump(sw, a, h)), False, False, 0)
            elif kind == "p":
                article.pack_start(self._para(text, "help-lead" if article.get_children() and
                                              len(article.get_children()) == 1 else "help-p"), False, False, 0)
            elif kind in ("ul", "ol"):
                row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
                row.set_margin_start(6)
                mark = _label(f'<span weight="bold">{extra}.</span>' if kind == "ol" else "•", "help-num",
                              wrap=False)
                mark.set_valign(Gtk.Align.START)
                row.pack_start(mark, False, False, 0)
                row.pack_start(_label(self.mark(text), "help-p", width=80), True, True, 0)
                article.pack_start(row, False, False, 0)
            elif kind == "img":
                shot = self._image(extra, text)
                if shot:
                    article.pack_start(shot, False, False, 6)
        links = re.findall(r"\]\((\d\d-[^)]+\.md)\)", "".join(b[1] for b in g["blocks"]))
        for slug in dict.fromkeys(links):
            j = next((k for k, x in enumerate(self.guides) if x["slug"] == slug), None)
            if j is not None:
                article.pack_start(_flat("help-link", _label(f"See: {inline(self.guides[j]['title'])}  ›",
                                                             "help-p", wrap=False),
                                         lambda j=j: self.show_guide(j)), False, False, 0)

        nav = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        nav.set_margin_top(14)
        if i > 0:
            nav.pack_start(self._nav("Previous", self.guides[i - 1]["title"], lambda: self.show_guide(i - 1),
                                     0.0), False, False, 0)
        if i < len(self.guides) - 1:
            nav.pack_end(self._nav("Next", self.guides[i + 1]["title"], lambda: self.show_guide(i + 1), 1.0),
                         False, False, 0)
        else:  # the last guide: nothing left to read
            nav.pack_end(self._return_button(), False, False, 0)
        self.outer.pack_start(nav, False, False, 0)
        self.show_all()
        self._rest_focus()
        ui_screen.fit(self)

    def _para(self, text, cls):
        return _label(self.mark(text), cls, width=80)

    def _nav(self, kicker, title, fn, xalign):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        box.pack_start(_label(kicker, "help-meta", xalign=xalign, wrap=False), False, False, 0)
        row = ui_icons.IconLabel(title, "help-p", icon=ui_icons.ICONS["Previous" if kicker == "Previous" else "Continue"],
                                 markup=f'<span weight="semibold">{inline(title)}</span>')
        row.set_halign(Gtk.Align.START if xalign == 0.0 else Gtk.Align.END)
        box.pack_start(row, False, False, 0)
        return _flat("help-nav", box, fn)

    def _image(self, rel, alt):
        path = os.path.join(HELP_DIR, rel)
        if not os.path.isfile(path):
            return None  # screenshot not added yet
        try:
            pb = GdkPixbuf.Pixbuf.new_from_file(path)
            max_w = ui_screen.px(IMAGE_MAX_W)  # drawn once at this screen's size, from a 2x picture: sharp
            if pb.get_width() > max_w:
                pb = pb.scale_simple(max_w, int(pb.get_height() * max_w / pb.get_width()),
                                     GdkPixbuf.InterpType.HYPER)
        except GLib.Error:
            return None
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        img = Gtk.Image.new_from_pixbuf(pb)
        img._loop_scaled = True  # already sized for this screen
        img.set_halign(Gtk.Align.START)
        img.get_style_context().add_class("help-shot")
        box.pack_start(img, False, False, 0)
        box.pack_start(_label(self.mark(alt), "help-caption", width=80), False, False, 0)
        return box

    @staticmethod
    def _jump(sw, article, widget):
        pos = widget.translate_coordinates(article, 0, 0)
        if pos:
            sw.get_vadjustment().set_value(max(0, pos[1] - 8))


class ReleaseNotesWindow(ui_modal.Modal):
    """What changed in each release, newest first (help/release-notes.md), opened from the version number.
    After LOTTO's and FEED's release notes: a heading per version and one-line bullet points, in a card over the
    blurred window."""

    def __init__(self, parent):
        super().__init__()
        try:
            with open(os.path.join(HELP_DIR, "release-notes.md"), encoding="utf-8") as f:
                blocks = parse(f.read())
        except OSError:
            blocks = [("h1", "Release Notes", None), ("p", "The release notes are not installed.", None)]
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        outer.set_size_request(840, 520)
        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        body.set_margin_end(12)
        sw.add(body)
        outer.pack_start(sw, True, True, 0)
        first_p = True
        for kind, text, _extra in blocks:
            if kind == "h1":
                body.pack_start(_label(f'<span weight="semibold">{inline(text)}</span>', "help-h1"), False, False, 0)
            elif kind in ("h2", "h3"):
                h = _label(f'<span weight="semibold">{inline(text)}</span>', "help-h2")
                h.set_margin_top(14)
                body.pack_start(h, False, False, 0)
            elif kind == "p":
                body.pack_start(_label(inline(text), "help-lead" if first_p else "help-p", width=80), False, False, 0)
                first_p = False
            elif kind in ("ul", "ol"):
                row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
                row.set_margin_start(6)
                mark = _label("•", "help-num", wrap=False)
                mark.set_valign(Gtk.Align.START)
                row.pack_start(mark, False, False, 0)
                row.pack_start(_label(inline(text), "help-p", width=80), True, True, 0)
                body.pack_start(row, False, False, 0)
        self.open(parent, outer)
