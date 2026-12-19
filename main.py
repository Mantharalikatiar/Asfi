# -*- coding: utf-8 -*-
"""
Asfi - Loan & Notes Manager (offline Android / desktop app, built with Kivy)

* Track money you borrowed: loans, payments, what is still remaining.
* Notes and reminders with date + time, add / edit / delete.
* All data stays on the phone (SQLite). No internet needed.
"""
import os
from datetime import datetime

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.lang import Builder
from kivy.metrics import dp
from kivy.properties import ListProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.image import Image
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.progressbar import ProgressBar
from kivy.uix.screenmanager import NoTransition, Screen, ScreenManager
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput

from store import Store

# ------------------------------------------------------------------ theme
BG = (0.01, 0.03, 0.10, 1)
PANEL = (0.05, 0.13, 0.32, 1)
PANEL_DARK = (0.03, 0.09, 0.23, 1)
BLUE = (0.10, 0.47, 0.98, 1)
GREEN = (0.10, 0.60, 0.30, 1)
RED = (0.80, 0.20, 0.22, 1)
GREY = (0.32, 0.42, 0.62, 1)
TXT = (1, 1, 1, 1)
MUTED = (0.65, 0.76, 0.95, 1)
GOOD = (0.45, 0.95, 0.60, 1)
BAD = (1.00, 0.55, 0.55, 1)
WARN = (1.00, 0.80, 0.30, 1)

Window.clearcolor = BG
try:
    Window.softinput_mode = "below_target"
except Exception:
    pass

KV = """
<Btn>:
    background_normal: ''
    background_down: ''
    background_color: 0, 0, 0, 0
    size_hint_y: None
    height: dp(44)
    bold: True
    font_size: '15sp'
    canvas.before:
        Color:
            rgba: self.bcolor if self.state == 'normal' else (self.bcolor[0] * 0.65, self.bcolor[1] * 0.65, self.bcolor[2] * 0.65, 1)
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(10)]

<WLabel>:
    size_hint_y: None
    text_size: self.width, None
    height: self.texture_size[1]
    halign: 'left'

<Panel>:
    canvas.before:
        Color:
            rgba: self.bg
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(14)]

<Card>:
    orientation: 'vertical'
    size_hint_y: None
    height: self.minimum_height
    padding: dp(12)
    spacing: dp(6)
"""
Builder.load_string(KV)


class Btn(Button):
    bcolor = ListProperty(BLUE)


class WLabel(Label):
    pass


class Panel(BoxLayout):
    bg = ListProperty(PANEL)


class Card(Panel):
    pass


# ---------------------------------------------------------------- helpers
def money(n):
    n = round(float(n), 2)
    if n == int(n):
        return "Rs {:,}".format(int(n))
    return "Rs {:,.2f}".format(n)


def today():
    return datetime.now().strftime("%Y-%m-%d")


def clean_date(s):
    s = (s or "").strip()
    try:
        return datetime.strptime(s, "%Y-%m-%d").strftime("%Y-%m-%d")
    except ValueError:
        raise ValueError("Date must look like 2026-12-31")


def clean_time(s):
    s = (s or "").strip()
    try:
        return datetime.strptime(s, "%H:%M").strftime("%H:%M")
    except ValueError:
        raise ValueError("Time must look like 18:30 (24-hour)")


def mklabel(text, size=15, color=TXT, bold=False, halign="left"):
    return WLabel(text=text, font_size="%dsp" % size, color=color,
                  bold=bold, halign=halign)


def mkbtn(text, cb, color=BLUE, height=44, size=15):
    b = Btn(text=text, bcolor=list(color), height=dp(height),
            font_size="%dsp" % size)
    b.bind(on_release=lambda *_: cb())
    return b


def mkrow(*widgets, **kw):
    row = BoxLayout(size_hint_y=None, height=dp(kw.get("height", 44)),
                    spacing=dp(8))
    for w in widgets:
        row.add_widget(w)
    return row


# -------------------------------------------------------------------- app
class AsfiApp(App):
    title = "Asfi"
    icon = "icon.png"

    def build(self):
        self.store = Store(os.path.join(self.user_data_dir, "asfi_data.db"))
        self.cur_person = None
        self.alerted = set()
        self.popups = []

        root = BoxLayout(orientation="vertical")
        root.add_widget(self._header())

        self.sm = ScreenManager(transition=NoTransition())
        self.dash_body = self._scroll_screen("dash")
        self.person_body = self._scroll_screen("person")
        self.notes_body = self._scroll_screen("notes")
        root.add_widget(self.sm)

        self.btn_dash = Btn(text="Dashboard", bcolor=list(BLUE))
        self.btn_dash.bind(on_release=lambda *_: self.go("dash"))
        self.btn_notes = Btn(text="Notes / Reminders", bcolor=list(GREY))
        self.btn_notes.bind(on_release=lambda *_: self.go("notes"))
        nav = BoxLayout(size_hint_y=None, height=dp(56), spacing=dp(8),
                        padding=[dp(8), dp(6), dp(8), dp(6)])
        nav.add_widget(self.btn_dash)
        nav.add_widget(self.btn_notes)
        root.add_widget(nav)

        Window.bind(on_keyboard=self._on_key)
        self.refresh()
        Clock.schedule_interval(self._check_reminders, 20)
        Clock.schedule_once(self._check_reminders, 1.5)
        return root

    def on_pause(self):
        return True

    # ------------------------------------------------------ layout bits
    def _header(self):
        head = Panel(size_hint_y=None, height=dp(92), bg=[0, 0, 0, 1],
                     padding=[dp(10), dp(8), dp(10), dp(8)])
        head.add_widget(Image(source="logo.png", fit_mode="contain"))
        return head

    def _scroll_screen(self, name):
        scr = Screen(name=name)
        sv = ScrollView(do_scroll_x=False)
        grid = GridLayout(cols=1, size_hint_y=None, spacing=dp(10),
                          padding=dp(10))
        grid.bind(minimum_height=grid.setter("height"))
        sv.add_widget(grid)
        scr.add_widget(sv)
        self.sm.add_widget(scr)
        return grid

    def go(self, name):
        self.sm.current = name
        self.btn_dash.bcolor = list(BLUE if name != "notes" else GREY)
        self.btn_notes.bcolor = list(BLUE if name == "notes" else GREY)
        self.refresh()

    def refresh(self):
        self._draw_dash()
        self._draw_person()
        self._draw_notes()

    def _on_key(self, window, key, *args):
        if key == 27:  # Android back button
            if self.popups:
                self.popups[-1].dismiss()
                return True
            if self.sm.current != "dash":
                self.go("dash")
                return True
        return False

    # --------------------------------------------------------- popups
    def _open(self, popup):
        self.popups.append(popup)
        popup.bind(on_dismiss=lambda p: self.popups.remove(p)
                   if p in self.popups else None)
        popup.open()

    def confirm(self, message, on_yes, yes_text="Delete"):
        box = BoxLayout(orientation="vertical", spacing=dp(10),
                        padding=dp(10))
        box.add_widget(mklabel(message, 16))
        pop = Popup(title="Please confirm", content=box, size_hint=(0.9, None),
                    height=dp(200), auto_dismiss=False)
        box.bind(minimum_height=lambda i, h: setattr(pop, "height", h + dp(96)))

        def yes():
            pop.dismiss()
            on_yes()
        box.add_widget(mkrow(mkbtn(yes_text, yes, RED),
                             mkbtn("Cancel", pop.dismiss, GREY)))
        self._open(pop)

    def form(self, title, fields, on_save):
        """fields: dicts with key, label, value, optional number/multi/hint.
        on_save(values) may raise ValueError(message) to show an error."""
        content = BoxLayout(orientation="vertical", spacing=dp(6),
                            padding=dp(10), size_hint_y=None)
        content.bind(minimum_height=content.setter("height"))
        inputs = {}
        for f in fields:
            content.add_widget(mklabel(f["label"], 13, MUTED))
            multi = f.get("multi", False)
            ti = TextInput(
                text=str(f.get("value", "")), multiline=multi,
                hint_text=f.get("hint", ""), font_size="16sp",
                size_hint_y=None, height=dp(96 if multi else 44),
                input_filter="float" if f.get("number") else None,
                background_color=(0.92, 0.96, 1, 1),
                foreground_color=(0, 0, 0, 1), cursor_color=(0, 0, 0, 1),
                hint_text_color=(0.45, 0.5, 0.6, 1),
                padding=[dp(10), dp(11), dp(10), dp(8)])
            inputs[f["key"]] = ti
            content.add_widget(ti)
        err = mklabel("", 13, BAD)
        content.add_widget(err)

        sv = ScrollView(do_scroll_x=False)
        sv.add_widget(content)
        pop = Popup(title=title, content=sv, size_hint=(0.94, None),
                    height=dp(300), auto_dismiss=False)
        content.bind(minimum_height=lambda i, h: setattr(
            pop, "height", min(h + dp(96), Window.height * 0.92)))

        def save():
            vals = dict((k, w.text) for k, w in inputs.items())
            try:
                on_save(vals)
            except ValueError as e:
                err.text = str(e)
                return
            pop.dismiss()
            self.refresh()

        content.add_widget(mkrow(mkbtn("Save", save, GREEN),
                                 mkbtn("Cancel", pop.dismiss, GREY)))
        self._open(pop)

    # ------------------------------------------------------- dashboard
    def _stat(self, title, value, color):
        p = Panel(orientation="vertical", padding=dp(6))
        p.add_widget(mklabel(title, 12, MUTED, halign="center"))
        p.add_widget(mklabel(money(value), 15, color, True, "center"))
        return p

    def _draw_dash(self):
        g = self.dash_body
        g.clear_widgets()
        people = self.store.people()
        tl = sum(p["loan"] for p in people)
        tp = sum(p["paid"] for p in people)
        row = BoxLayout(size_hint_y=None, height=dp(72), spacing=dp(8))
        row.add_widget(self._stat("Total Loan", tl, TXT))
        row.add_widget(self._stat("Paid", tp, GOOD))
        row.add_widget(self._stat("Remaining", tl - tp, BAD))
        g.add_widget(row)
        g.add_widget(mkbtn("+ Add Person", lambda: self.person_form(None)))
        if not people:
            g.add_widget(mklabel(
                "No records yet.\nTap '+ Add Person' to add the first one.",
                15, MUTED, halign="center"))
        for p in people:
            g.add_widget(self._person_card(p))

    def _person_card(self, p):
        c = Card()
        c.add_widget(mklabel(p["name"] + ("   (cleared)" if p["loan"] > 0 and p["left"] <= 0 else ""),
                             19, TXT, True))
        c.add_widget(mklabel("Loan: %s     Paid: %s" % (money(p["loan"]), money(p["paid"])),
                             14, MUTED))
        c.add_widget(mklabel("Remaining: " + money(p["left"]), 17,
                             BAD if p["left"] > 0 else GOOD, True))
        c.add_widget(mklabel("Last payment: " + (p["last_payment"] or "none yet"),
                             13, MUTED))
        pc = min(100, p["paid"] * 100.0 / p["loan"]) if p["loan"] > 0 else 0
        c.add_widget(ProgressBar(max=100, value=pc, size_hint_y=None,
                                 height=dp(10)))
        pid = p["id"]
        c.add_widget(mkbtn("Open", lambda: self.open_person(pid), BLUE, 40))
        return c

    def open_person(self, pid):
        self.cur_person = pid
        self.go("person")

    # ---------------------------------------------------------- person
    def _draw_person(self):
        g = self.person_body
        g.clear_widgets()
        p = self.store.person(self.cur_person) if self.cur_person else None
        if not p:
            return
        pid = p["id"]
        g.add_widget(mkbtn("< Back to Dashboard", lambda: self.go("dash"), GREY, 40))

        c = Card()
        c.add_widget(mklabel(p["name"], 21, TXT, True))
        if p["phone"]:
            c.add_widget(mklabel("Phone: " + p["phone"], 14, MUTED))
        c.add_widget(mklabel("Total loan: " + money(p["loan"]), 15, TXT))
        c.add_widget(mklabel("Paid: " + money(p["paid"]), 15, GOOD))
        c.add_widget(mklabel("Remaining: " + money(p["left"]), 18,
                             BAD if p["left"] > 0 else GOOD, True))
        c.add_widget(mkrow(
            mkbtn("+ Payment", lambda: self.entry_form(pid, "payment", None), GREEN),
            mkbtn("+ More Loan", lambda: self.entry_form(pid, "loan", None), BLUE)))
        c.add_widget(mkrow(
            mkbtn("Edit Person", lambda: self.person_form(pid), GREY, 40),
            mkbtn("Delete", lambda: self.confirm(
                "Delete %s and all their records?" % p["name"],
                lambda: self._delete_person(pid)), RED, 40), height=40))
        g.add_widget(c)

        g.add_widget(mklabel("History", 17, MUTED, True))
        if not p["items"]:
            g.add_widget(mklabel("No entries yet.", 14, MUTED))
        for e in p["items"]:
            g.add_widget(self._entry_card(pid, e))

    def _entry_card(self, pid, e):
        c = Card(bg=list(PANEL_DARK))
        is_pay = e["kind"] == "payment"
        c.add_widget(mklabel(("Payment: " if is_pay else "Loan: ") + money(e["amount"]),
                             16, GOOD if is_pay else BAD, True))
        c.add_widget(mklabel(e["date"] + (("  -  " + e["note"]) if e["note"] else ""),
                             13, MUTED))
        eid = e["id"]
        c.add_widget(mkrow(
            mkbtn("Edit", lambda: self.entry_form(pid, e["kind"], e), GREY, 36, 13),
            mkbtn("Delete", lambda: self.confirm(
                "Delete this entry?", lambda: self._delete_entry(eid)), RED, 36, 13),
            height=36))
        return c

    def _delete_person(self, pid):
        self.store.delete_person(pid)
        self.cur_person = None
        self.go("dash")

    def _delete_entry(self, eid):
        self.store.delete_entry(eid)
        self.refresh()

    # ----------------------------------------------------------- forms
    def person_form(self, pid):
        p = self.store.person(pid) if pid else {"name": "", "phone": ""}

        def save(v):
            new_id = self.store.save_person(pid, v["name"], v["phone"])
            if not pid:
                self.cur_person = None
            return new_id

        self.form("Edit Person" if pid else "Add Person", [
            {"key": "name", "label": "Name", "value": p["name"]},
            {"key": "phone", "label": "Phone (optional)", "value": p["phone"]},
        ], save)

    def entry_form(self, pid, kind, e):
        e = e or {"amount": "", "date": today(), "note": ""}
        amount = e["amount"]
        if amount != "" and float(amount) == int(float(amount)):
            amount = int(float(amount))

        def save(v):
            self.store.save_entry(e.get("id"), pid, kind, v["amount"],
                                  clean_date(v["date"]), v["note"])

        name = "Payment" if kind == "payment" else "Loan"
        self.form(("Edit " if e.get("id") else "Add ") + name, [
            {"key": "amount", "label": "Amount (Rs)", "value": amount,
             "number": True},
            {"key": "date", "label": "Date (YYYY-MM-DD)", "value": e["date"]},
            {"key": "note", "label": "Note (optional)", "value": e["note"]},
        ], save)

    # ----------------------------------------------------------- notes
    def _draw_notes(self):
        g = self.notes_body
        g.clear_widgets()
        g.add_widget(mkbtn("+ New Note / Reminder", lambda: self.note_form(None)))
        notes = self.store.notes()
        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        if not notes:
            g.add_widget(mklabel(
                "No notes yet.\nTap the button above to add one.",
                15, MUTED, halign="center"))
        for n in notes:
            g.add_widget(self._note_card(n, now))

    def _note_card(self, n, now):
        done = bool(n["done"])
        overdue = (not done) and n["remind_at"] and n["remind_at"] <= now
        c = Card(bg=list(PANEL_DARK if done else PANEL))
        c.add_widget(mklabel(("[Done]  " if done else "") + n["title"], 17,
                             MUTED if done else TXT, True))
        if n["body"]:
            c.add_widget(mklabel(n["body"], 14, MUTED))
        if n["remind_at"]:
            c.add_widget(mklabel(
                ("Reminder due: " if overdue else "Reminder: ") + n["remind_at"],
                13, WARN if overdue else MUTED, overdue))
        nid = n["id"]
        c.add_widget(mkrow(
            mkbtn("Reopen" if done else "Done", lambda: self._toggle(nid, not done),
                  GREEN, 36, 13),
            mkbtn("Edit", lambda: self.note_form(n), GREY, 36, 13),
            mkbtn("Delete", lambda: self.confirm(
                "Delete this note?", lambda: self._delete_note(nid)), RED, 36, 13),
            height=36))
        return c

    def _toggle(self, nid, done):
        self.store.set_done(nid, done)
        self.refresh()

    def _delete_note(self, nid):
        self.store.delete_note(nid)
        self.refresh()

    def note_form(self, n):
        n = n or {"title": "", "body": "", "remind_at": ""}
        d, t = "", ""
        if n["remind_at"]:
            d, t = n["remind_at"].split(" ")

        def save(v):
            title = v["title"].strip()
            if not title:
                raise ValueError("Please enter a title")
            dd, tt = v["date"].strip(), v["time"].strip()
            remind = ""
            if dd or tt:
                if not dd:
                    raise ValueError("Enter a date for the reminder")
                remind = clean_date(dd) + " " + (clean_time(tt) if tt else "09:00")
            self.store.save_note(n.get("id"), title, v["body"], remind)
            self.alerted.discard(n.get("id"))

        self.form("Edit Note" if n.get("id") else "New Note", [
            {"key": "title", "label": "Title", "value": n["title"]},
            {"key": "body", "label": "Details (optional)", "value": n["body"],
             "multi": True},
            {"key": "date", "label": "Reminder date (optional)  YYYY-MM-DD",
             "value": d},
            {"key": "time", "label": "Reminder time  HH:MM (24-hour)",
             "value": t, "hint": "09:00"},
        ], save)

    # -------------------------------------------------------- reminders
    def _check_reminders(self, dt):
        if any(getattr(p, "_is_alert", False) for p in self.popups):
            return
        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        for n in self.store.due_notes(now):
            if n["id"] in self.alerted:
                continue
            self.alerted.add(n["id"])
            self._show_alert(n)
            break

    def _show_alert(self, n):
        box = BoxLayout(orientation="vertical", spacing=dp(10), padding=dp(10))
        box.add_widget(mklabel(n["title"], 18, TXT, True))
        if n["body"]:
            box.add_widget(mklabel(n["body"], 14, MUTED))
        box.add_widget(mklabel("Set for " + n["remind_at"], 13, WARN))
        pop = Popup(title="Reminder", content=box, size_hint=(0.9, None),
                    height=dp(260), auto_dismiss=False)
        box.bind(minimum_height=lambda i, h: setattr(pop, "height", h + dp(96)))
        pop._is_alert = True

        def done():
            self.store.set_done(n["id"], True)
            pop.dismiss()
            self.refresh()
        box.add_widget(mkrow(mkbtn("Mark Done", done, GREEN),
                             mkbtn("Later", pop.dismiss, GREY)))
        self._open(pop)


if __name__ == "__main__":
    AsfiApp().run()
