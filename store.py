# -*- coding: utf-8 -*-
"""Asfi - local SQLite storage (pure Python, no Kivy needed)."""
import sqlite3


class Store(object):
    def __init__(self, path):
        self.path = path
        con = self._con()
        con.executescript("""
        CREATE TABLE IF NOT EXISTS people(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            phone TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS entries(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            person_id INTEGER NOT NULL,
            kind TEXT NOT NULL,
            amount REAL NOT NULL,
            date TEXT NOT NULL,
            note TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS notes(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            body TEXT DEFAULT '',
            remind_at TEXT DEFAULT '',
            done INTEGER DEFAULT 0);
        """)
        con.commit()
        con.close()

    def _con(self):
        con = sqlite3.connect(self.path)
        con.row_factory = sqlite3.Row
        return con

    def _run(self, sql, args=()):
        con = self._con()
        try:
            cur = con.execute(sql, args)
            con.commit()
            return cur.lastrowid
        finally:
            con.close()

    def _all(self, sql, args=()):
        con = self._con()
        try:
            return [dict(r) for r in con.execute(sql, args)]
        finally:
            con.close()

    # ---------------------------------------------------------- people
    def people(self):
        out = []
        for p in self._all("SELECT * FROM people ORDER BY name COLLATE NOCASE"):
            out.append(self._with_totals(p))
        return out

    def person(self, pid):
        rows = self._all("SELECT * FROM people WHERE id=?", (pid,))
        return self._with_totals(rows[0]) if rows else None

    def _with_totals(self, p):
        items = self._all(
            "SELECT id, kind, amount, date, note FROM entries WHERE person_id=? "
            "ORDER BY date DESC, id DESC", (p["id"],))
        loan = sum(i["amount"] for i in items if i["kind"] == "loan")
        paid = sum(i["amount"] for i in items if i["kind"] == "payment")
        pays = [i["date"] for i in items if i["kind"] == "payment"]
        p["items"] = items
        p["loan"] = loan
        p["paid"] = paid
        p["left"] = loan - paid
        p["last_payment"] = max(pays) if pays else ""
        return p

    def save_person(self, pid, name, phone):
        name = (name or "").strip()
        if not name:
            raise ValueError("Please enter a name")
        if pid:
            self._run("UPDATE people SET name=?, phone=? WHERE id=?",
                      (name, (phone or "").strip(), pid))
            return pid
        return self._run("INSERT INTO people(name, phone) VALUES(?,?)",
                         (name, (phone or "").strip()))

    def delete_person(self, pid):
        self._run("DELETE FROM entries WHERE person_id=?", (pid,))
        self._run("DELETE FROM people WHERE id=?", (pid,))

    # --------------------------------------------------------- entries
    def save_entry(self, eid, person_id, kind, amount, date, note):
        if kind not in ("loan", "payment"):
            raise ValueError("Bad entry type")
        try:
            amount = float(amount)
        except (TypeError, ValueError):
            raise ValueError("Enter a valid amount")
        if amount <= 0:
            raise ValueError("Amount must be more than 0")
        if eid:
            self._run("UPDATE entries SET amount=?, date=?, note=? WHERE id=?",
                      (amount, date, (note or "").strip(), eid))
            return eid
        return self._run(
            "INSERT INTO entries(person_id, kind, amount, date, note) VALUES(?,?,?,?,?)",
            (person_id, kind, amount, date, (note or "").strip()))

    def delete_entry(self, eid):
        self._run("DELETE FROM entries WHERE id=?", (eid,))

    # ----------------------------------------------------------- notes
    def notes(self):
        return self._all(
            "SELECT id, title, body, remind_at, done FROM notes "
            "ORDER BY done ASC, CASE WHEN remind_at='' THEN 1 ELSE 0 END, "
            "remind_at ASC, id DESC")

    def save_note(self, nid, title, body, remind_at):
        title = (title or "").strip()
        if not title:
            raise ValueError("Please enter a title")
        if nid:
            self._run("UPDATE notes SET title=?, body=?, remind_at=? WHERE id=?",
                      (title, (body or "").strip(), remind_at or "", nid))
            return nid
        return self._run("INSERT INTO notes(title, body, remind_at) VALUES(?,?,?)",
                         (title, (body or "").strip(), remind_at or ""))

    def set_done(self, nid, done):
        self._run("UPDATE notes SET done=? WHERE id=?", (1 if done else 0, nid))

    def delete_note(self, nid):
        self._run("DELETE FROM notes WHERE id=?", (nid,))

    def due_notes(self, now_str):
        return self._all(
            "SELECT id, title, body, remind_at FROM notes "
            "WHERE done=0 AND remind_at != '' AND remind_at <= ? ORDER BY remind_at",
            (now_str,))
