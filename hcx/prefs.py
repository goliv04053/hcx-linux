"""Preferences window, keyboard shortcuts window and the remembered window
size, following the GNOME HIG (Preferences, Keyboard Shortcuts, Windows)."""

import json
import os

from gi.repository import Adw, Gio, GLib, Gtk

from . import i18n
from .i18n import N_, _

STATE_FILE = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"),
                          "hcx", "window.json")
DEFAULT_SIZE = (800, 560)     # fits a 1024×600 screen (HIG: Scaling & Adaptiveness)


# -- window size -----------------------------------------------------------------------
def load_window_state():
    """{"width", "height", "maximized"} from the last closed window."""
    state = {"width": DEFAULT_SIZE[0], "height": DEFAULT_SIZE[1], "maximized": False, "saved": False}
    try:
        with open(STATE_FILE, encoding="utf-8") as fh:
            data = json.load(fh)
        w, h = int(data.get("width", 0)), int(data.get("height", 0))
        if w >= 360 and h >= 294:
            state.update(width=w, height=h, saved=True)
        state["maximized"] = bool(data.get("maximized", False))
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return state


def save_window_state(win):
    try:
        maximized = bool(win.is_maximized())
        w, h = win.get_default_size()
        old = load_window_state()
        if maximized or w <= 0 or h <= 0:     # keep the size it had before it was maximized
            w, h = old["width"], old["height"]
        os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
        with open(STATE_FILE, "w", encoding="utf-8") as fh:
            json.dump({"width": w, "height": h, "maximized": maximized}, fh)
    except OSError:
        pass


# -- preferences -----------------------------------------------------------------------
def show_preferences(parent):
    app = Gio.Application.get_default()
    dlg = Adw.PreferencesDialog(title=_("Preferences"), search_enabled=True)
    page = Adw.PreferencesPage(title=_("General"), icon_name="preferences-system-symbolic")
    group = Adw.PreferencesGroup(title=_("Language"),
                                 description=_("The language of HCX’s own windows and menus. "
                                               "Stacks keep their own text."))
    codes = [""] + i18n.available_languages()
    names = [_("System Default")] + [i18n.language_name(c) for c in codes[1:]]
    row = Adw.ComboRow(title=_("Language"), model=Gtk.StringList.new(names))
    cur = i18n.saved_language()
    row.set_selected(codes.index(cur) if cur in codes else 0)

    def changed(r, _p):
        code = codes[r.get_selected()]
        if code == i18n.saved_language():
            return
        i18n.save_language(code)
        act = app.lookup_action("language") if app is not None else None
        if act is not None:
            act.set_state(GLib.Variant.new_string(code))
        t = Adw.Toast(title=i18n.translate_to(code, N_("The new language is used after HCX restarts")),
                      button_label=i18n.translate_to(code, N_("Restart Now")), action_name="app.restart",
                      timeout=8)
        dlg.add_toast(t)
    row.connect("notify::selected", changed)
    group.add(row)
    page.add(group)
    dlg.add(page)
    dlg.present(parent)
    return dlg


# -- keyboard shortcuts ----------------------------------------------------------------
# (section, [(title, accelerators separated by spaces)]); kept in step with
# app.WIN_ACCELS and HCXWindow._on_key.
SHORTCUTS = [
    (N_("General"), [
        (N_("Open Stack"), "<Ctrl>o"),
        (N_("New Window"), "<Ctrl>n"),
        (N_("Close Window"), "<Ctrl>w"),
        (N_("Quit"), "<Ctrl>q"),
        (N_("Preferences"), "<Ctrl>comma"),
        (N_("Keyboard Shortcuts"), "<Ctrl>question"),
        (N_("Main Menu"), "F10"),
    ]),
    (N_("Cards"), [
        (N_("Previous Card"), "Left Page_Up"),
        (N_("Next Card"), "Right Page_Down space"),
        (N_("First Card"), "Home <Ctrl>Home <Ctrl>1"),
        (N_("Last Card"), "End <Ctrl>End <Ctrl>4"),
        (N_("Back"), "<Alt>Left BackSpace"),
        (N_("Forward"), "<Alt>Right"),
    ]),
    (N_("Find and Export"), [
        (N_("Find"), "<Ctrl>f"),
        (N_("Find Next"), "<Ctrl>g"),
        (N_("Find Previous"), "<Shift><Ctrl>g"),
        (N_("Save Changes"), "<Ctrl>s"),
        (N_("Print Card"), "<Ctrl>p"),
        (N_("Copy Card as Image"), "<Shift><Ctrl>c"),
    ]),
    (N_("View"), [
        (N_("Zoom In"), "<Ctrl>plus"),
        (N_("Zoom Out"), "<Ctrl>minus"),
        (N_("Normal Size"), "<Ctrl>0"),
        (N_("Inspector"), "F9 <Ctrl>i"),
    ]),
    (N_("Editing"), [
        (N_("Browse Tool"), "Escape <Ctrl>Tab"),
        (N_("Edit Background"), "<Ctrl>b"),
        (N_("Move Button or Field"), "Left Right Up Down"),
        (N_("Move by 10 Points"), "<Shift>Left <Shift>Right <Shift>Up <Shift>Down"),
        (N_("Delete Button or Field"), "Delete"),
        (N_("Undo"), "<Ctrl>z"),
        (N_("Stop Script"), "Escape <Ctrl>period"),
    ]),
]


def show_shortcuts(parent):
    if hasattr(Adw, "ShortcutsDialog"):            # libadwaita 1.8
        dlg = Adw.ShortcutsDialog()
        for title, items in SHORTCUTS:
            sec = Adw.ShortcutsSection(title=_(title))
            for name, accel in items:
                sec.add(Adw.ShortcutsItem(title=_(name), accelerator=accel))
            dlg.add(sec)
        dlg.present(parent)
        return dlg
    # older libadwaita: GTK's shortcuts window, built from XML so it works on every GTK 4
    esc = GLib.markup_escape_text
    groups = "".join(
        '<child><object class="GtkShortcutsGroup"><property name="title">%s</property>%s</object></child>'
        % (esc(_(title)), "".join(
            '<child><object class="GtkShortcutsShortcut"><property name="title">%s</property>'
            '<property name="accelerator">%s</property></object></child>' % (esc(_(name)), esc(accel))
            for name, accel in items))
        for title, items in SHORTCUTS)
    xml = ('<interface><object class="GtkShortcutsWindow" id="w"><property name="modal">1</property>'
           '<child><object class="GtkShortcutsSection"><property name="section-name">main</property>'
           '<property name="max-height">14</property>%s</object></child></object></interface>' % groups)
    b = Gtk.Builder.new_from_string(xml, -1)
    w = b.get_object("w")
    if parent is not None:
        w.set_transient_for(parent)
    w.present()
    return w
