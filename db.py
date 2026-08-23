"""
Jednoducha SQLite databaza na sledovanie banku a historie tipov.

POZOR - dolezite obmedzenie: na Streamlit Community Cloud je subor databazy
ulozeny v kontajneri appky. Pocas beznej prevadzky (appka bezi, restartuje sa
sama, ludia ju pouzivaju) data prezivaju. Ak ale appku znova nasadis (zmenis
kod a Streamlit ju prebuduje) alebo ju niekto manualne "Reboot"-ne, subor sa
moze vynulovat. Pre naozaj trvaly ulozny priestor by bolo treba externu
databazu (napr. Supabase) - to sa da spravit neskor, ak sa ukaze potrebne.
"""

import sqlite3
from contextlib import contextmanager
from datetime import datetime

DB_PATH = "edge_xi.db"
DEFAULT_BANK = 10.0


@contextmanager
def _connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    with _connect() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS bankroll_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                bank REAL NOT NULL,
                note TEXT
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS tips (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                placed_at TEXT NOT NULL,
                match TEXT NOT NULL,
                market TEXT NOT NULL,
                outcome TEXT NOT NULL,
                bookmaker TEXT,
                odds REAL NOT NULL,
                edge REAL,
                stake REAL NOT NULL,
                status TEXT NOT NULL DEFAULT 'open',
                result TEXT,
                profit REAL,
                settled_at TEXT
            )
        """)
        existing = conn.execute("SELECT COUNT(*) AS c FROM bankroll_log").fetchone()
        if existing["c"] == 0:
            conn.execute(
                "INSERT INTO bankroll_log (timestamp, bank, note) VALUES (?, ?, ?)",
                (datetime.now().isoformat(), DEFAULT_BANK, "počiatočný bank"),
            )


def get_current_bank() -> float:
    with _connect() as conn:
        row = conn.execute(
            "SELECT bank FROM bankroll_log ORDER BY id DESC LIMIT 1"
        ).fetchone()
        return row["bank"] if row else DEFAULT_BANK


def set_bank(value: float, note: str = "manuálna úprava"):
    with _connect() as conn:
        conn.execute(
            "INSERT INTO bankroll_log (timestamp, bank, note) VALUES (?, ?, ?)",
            (datetime.now().isoformat(), round(value, 2), note),
        )


def get_bankroll_history() -> list[dict]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT timestamp, bank, note FROM bankroll_log ORDER BY id ASC"
        ).fetchall()
        return [dict(r) for r in rows]


def log_tip(match: str, market: str, outcome: str, bookmaker: str, odds: float,
            edge: float, stake: float) -> int:
    with _connect() as conn:
        cur = conn.execute(
            """INSERT INTO tips (placed_at, match, market, outcome, bookmaker, odds, edge, stake, status)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'open')""",
            (datetime.now().isoformat(), match, market, outcome, bookmaker, odds, edge, stake),
        )
        return cur.lastrowid


def list_open_tips() -> list[dict]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM tips WHERE status = 'open' ORDER BY id DESC"
        ).fetchall()
        return [dict(r) for r in rows]


def list_all_tips(limit: int = 50) -> list[dict]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM tips ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]


def settle_tip(tip_id: int, won: bool):
    """Oznaci tip ako vyhrany/prehrany, upravi bank a zaloguje zmenu do bankroll_log."""
    with _connect() as conn:
        tip = conn.execute("SELECT * FROM tips WHERE id = ?", (tip_id,)).fetchone()
        if not tip:
            return
        stake = tip["stake"]
        odds = tip["odds"]
        profit = round(stake * (odds - 1), 2) if won else -stake
        conn.execute(
            "UPDATE tips SET status = ?, result = ?, profit = ?, settled_at = ? WHERE id = ?",
            ("settled", "won" if won else "lost", profit, datetime.now().isoformat(), tip_id),
        )
        current_bank = conn.execute(
            "SELECT bank FROM bankroll_log ORDER BY id DESC LIMIT 1"
        ).fetchone()["bank"]
        new_bank = round(current_bank + profit, 2)
        note = f"{'výhra' if won else 'prehra'}: {tip['match']} ({tip['outcome']})"
        conn.execute(
            "INSERT INTO bankroll_log (timestamp, bank, note) VALUES (?, ?, ?)",
            (datetime.now().isoformat(), new_bank, note),
        )


def is_duplicate_open_tip(match: str, market: str, outcome: str) -> bool:
    """Zabrani dvojitemu zaznamenaniu tej istej stavky pri opakovanom kliknuti."""
    with _connect() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS c FROM tips WHERE match = ? AND market = ? AND outcome = ? AND status = 'open'",
            (match, market, outcome),
        ).fetchone()
        return row["c"] > 0
