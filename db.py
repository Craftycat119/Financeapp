"""
Слой базы данных приложения "Личный финансовый помощник".
Данные хранятся локально в SQLite. Путь к файлу данных зависит от вошедшего пользователя
(см. auth.py) — так у каждого аккаунта своя база, которую можно разместить в облачной папке.
"""

import sqlite3
import os
from datetime import datetime, date, timedelta

_DEFAULT_DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "finance.db")
DB_PATH = _DEFAULT_DB_PATH


def set_db_path(path):
    """Переключает файл данных (используется после входа в аккаунт)."""
    global DB_PATH
    DB_PATH = path


def get_connection():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    os.makedirs(os.path.dirname(os.path.abspath(DB_PATH)), exist_ok=True)
    conn = get_connection()
    cur = conn.cursor()

    cur.executescript(
        """
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT
        );

        CREATE TABLE IF NOT EXISTS expense_categories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            month_limit REAL DEFAULT 0,
            limit_currency TEXT NOT NULL DEFAULT 'RUB'
        );

        CREATE TABLE IF NOT EXISTS expenses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            category_id INTEGER NOT NULL,
            place TEXT,
            amount REAL NOT NULL,
            currency TEXT NOT NULL DEFAULT 'RUB',
            date TEXT NOT NULL,
            comment TEXT,
            FOREIGN KEY (category_id) REFERENCES expense_categories(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS income_sections (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE
        );

        CREATE TABLE IF NOT EXISTS income_subsections (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            section_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            FOREIGN KEY (section_id) REFERENCES income_sections(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS income_entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            subsection_id INTEGER NOT NULL,
            amount REAL NOT NULL,
            currency TEXT NOT NULL DEFAULT 'RUB',
            date TEXT NOT NULL,
            comment TEXT,
            FOREIGN KEY (subsection_id) REFERENCES income_subsections(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS recurring_operations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            op_type TEXT NOT NULL,          -- 'expense' или 'income'
            target_id INTEGER NOT NULL,     -- category_id или subsection_id
            label TEXT,                     -- место (для расходов) / комментарий
            amount REAL NOT NULL,
            currency TEXT NOT NULL DEFAULT 'RUB',
            frequency TEXT NOT NULL,        -- 'daily','weekly','monthly'
            next_date TEXT NOT NULL,
            active INTEGER NOT NULL DEFAULT 1
        );

        CREATE TABLE IF NOT EXISTS portfolio_assets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            asset_type TEXT NOT NULL,       -- 'crypto' или 'stock'
            exchange TEXT NOT NULL,
            ticker TEXT NOT NULL,
            display_name TEXT,
            quantity REAL NOT NULL,
            buy_price REAL NOT NULL,
            currency TEXT NOT NULL DEFAULT 'USD',
            date_added TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS price_alerts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            asset_id INTEGER NOT NULL,
            target_price REAL NOT NULL,
            direction TEXT NOT NULL DEFAULT 'above',
            currency TEXT NOT NULL DEFAULT 'USD',
            triggered INTEGER NOT NULL DEFAULT 0,
            FOREIGN KEY (asset_id) REFERENCES portfolio_assets(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS portfolio_snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts TEXT NOT NULL,
            total_value REAL NOT NULL,
            base_currency TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS accounts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            number TEXT,
            currency TEXT NOT NULL DEFAULT 'RUB',
            initial_balance REAL NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS account_transfers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            from_account_id INTEGER NOT NULL,
            to_account_id INTEGER NOT NULL,
            amount REAL NOT NULL,
            currency TEXT NOT NULL,
            date TEXT NOT NULL,
            comment TEXT,
            FOREIGN KEY (from_account_id) REFERENCES accounts(id) ON DELETE CASCADE,
            FOREIGN KEY (to_account_id) REFERENCES accounts(id) ON DELETE CASCADE
        );
        """
    )
    conn.commit()

    # --- Миграции для баз, созданных предыдущими версиями приложения ---
    for stmt in (
        "ALTER TABLE price_alerts ADD COLUMN currency TEXT NOT NULL DEFAULT 'USD'",
        "ALTER TABLE expense_categories ADD COLUMN limit_currency TEXT NOT NULL DEFAULT 'RUB'",
        "ALTER TABLE expenses ADD COLUMN account_id INTEGER",
        "ALTER TABLE income_entries ADD COLUMN account_id INTEGER",
        "ALTER TABLE recurring_operations ADD COLUMN account_id INTEGER",
    ):
        try:
            cur.execute(stmt)
            conn.commit()
        except sqlite3.OperationalError:
            pass  # колонка уже существует

    defaults = {"base_currency": "RUB", "theme": "light"}
    for k, v in defaults.items():
        cur.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (k, v))
    conn.commit()
    conn.close()


# ---------- Настройки ----------

def get_setting(key, default=None):
    conn = get_connection()
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    conn.close()
    return row["value"] if row else default


def set_setting(key, value):
    conn = get_connection()
    conn.execute(
        "INSERT INTO settings (key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )
    conn.commit()
    conn.close()


# ---------- Категории расходов ----------

def add_expense_category(name):
    conn = get_connection()
    try:
        conn.execute("INSERT INTO expense_categories (name) VALUES (?)", (name,))
        conn.commit()
    except sqlite3.IntegrityError:
        pass
    conn.close()


def get_expense_categories():
    conn = get_connection()
    rows = conn.execute("SELECT * FROM expense_categories ORDER BY name").fetchall()
    conn.close()
    return rows


def delete_expense_category(cat_id):
    conn = get_connection()
    conn.execute("DELETE FROM expense_categories WHERE id = ?", (cat_id,))
    conn.commit()
    conn.close()


def set_category_limit(cat_id, month_limit, limit_currency="RUB"):
    conn = get_connection()
    conn.execute(
        "UPDATE expense_categories SET month_limit = ?, limit_currency = ? WHERE id = ?",
        (month_limit, limit_currency, cat_id),
    )
    conn.commit()
    conn.close()


# ---------- Расходы ----------

def add_expense(category_id, place, amount, currency, dt, comment="", account_id=None):
    conn = get_connection()
    conn.execute(
        "INSERT INTO expenses (category_id, place, amount, currency, date, comment, account_id) VALUES (?,?,?,?,?,?,?)",
        (category_id, place, amount, currency, dt, comment, account_id),
    )
    conn.commit()
    conn.close()


def get_expenses(date_from=None, date_to=None, category_id=None, search=None, account_id=None):
    conn = get_connection()
    q = """SELECT e.*, c.name AS category_name, a.name AS account_name FROM expenses e
           JOIN expense_categories c ON e.category_id = c.id
           LEFT JOIN accounts a ON e.account_id = a.id
           WHERE 1=1"""
    params = []
    if date_from:
        q += " AND e.date >= ?"
        params.append(date_from)
    if date_to:
        q += " AND e.date <= ?"
        params.append(date_to)
    if category_id:
        q += " AND e.category_id = ?"
        params.append(category_id)
    if account_id:
        q += " AND e.account_id = ?"
        params.append(account_id)
    if search:
        q += " AND (e.place LIKE ? OR e.comment LIKE ?)"
        params.extend([f"%{search}%", f"%{search}%"])
    q += " ORDER BY e.date DESC"
    rows = conn.execute(q, params).fetchall()
    conn.close()
    return rows


def delete_expense(expense_id):
    conn = get_connection()
    conn.execute("DELETE FROM expenses WHERE id = ?", (expense_id,))
    conn.commit()
    conn.close()


# ---------- Доходы: разделы / подпункты / записи ----------

def add_income_section(name):
    conn = get_connection()
    try:
        conn.execute("INSERT INTO income_sections (name) VALUES (?)", (name,))
        conn.commit()
    except sqlite3.IntegrityError:
        pass
    conn.close()


def get_income_sections():
    conn = get_connection()
    rows = conn.execute("SELECT * FROM income_sections ORDER BY name").fetchall()
    conn.close()
    return rows


def delete_income_section(section_id):
    conn = get_connection()
    conn.execute("DELETE FROM income_sections WHERE id = ?", (section_id,))
    conn.commit()
    conn.close()


def add_income_subsection(section_id, name):
    conn = get_connection()
    conn.execute("INSERT INTO income_subsections (section_id, name) VALUES (?, ?)", (section_id, name))
    conn.commit()
    conn.close()


def get_income_subsections(section_id=None):
    conn = get_connection()
    if section_id:
        rows = conn.execute(
            "SELECT * FROM income_subsections WHERE section_id = ? ORDER BY name", (section_id,)
        ).fetchall()
    else:
        rows = conn.execute(
            """SELECT isub.*, isec.name AS section_name FROM income_subsections isub
               JOIN income_sections isec ON isub.section_id = isec.id
               ORDER BY isec.name, isub.name"""
        ).fetchall()
    conn.close()
    return rows


def delete_income_subsection(sub_id):
    conn = get_connection()
    conn.execute("DELETE FROM income_subsections WHERE id = ?", (sub_id,))
    conn.commit()
    conn.close()


def add_income_entry(subsection_id, amount, currency, dt, comment="", account_id=None):
    conn = get_connection()
    conn.execute(
        "INSERT INTO income_entries (subsection_id, amount, currency, date, comment, account_id) VALUES (?,?,?,?,?,?)",
        (subsection_id, amount, currency, dt, comment, account_id),
    )
    conn.commit()
    conn.close()


def get_income_entries(date_from=None, date_to=None, section_id=None, subsection_id=None, search=None, account_id=None):
    conn = get_connection()
    q = """SELECT ie.*, isub.name AS subsection_name, isub.section_id AS section_id,
                  isec.name AS section_name, a.name AS account_name
           FROM income_entries ie
           JOIN income_subsections isub ON ie.subsection_id = isub.id
           JOIN income_sections isec ON isub.section_id = isec.id
           LEFT JOIN accounts a ON ie.account_id = a.id
           WHERE 1=1"""
    params = []
    if date_from:
        q += " AND ie.date >= ?"
        params.append(date_from)
    if date_to:
        q += " AND ie.date <= ?"
        params.append(date_to)
    if section_id:
        q += " AND isec.id = ?"
        params.append(section_id)
    if subsection_id:
        q += " AND isub.id = ?"
        params.append(subsection_id)
    if account_id:
        q += " AND ie.account_id = ?"
        params.append(account_id)
    if search:
        q += " AND ie.comment LIKE ?"
        params.append(f"%{search}%")
    q += " ORDER BY ie.date DESC"
    rows = conn.execute(q, params).fetchall()
    conn.close()
    return rows


def delete_income_entry(entry_id):
    conn = get_connection()
    conn.execute("DELETE FROM income_entries WHERE id = ?", (entry_id,))
    conn.commit()
    conn.close()


# ---------- Повторяющиеся операции ----------

def add_recurring(op_type, target_id, label, amount, currency, frequency, next_date, account_id=None):
    conn = get_connection()
    conn.execute(
        """INSERT INTO recurring_operations
           (op_type, target_id, label, amount, currency, frequency, next_date, account_id)
           VALUES (?,?,?,?,?,?,?,?)""",
        (op_type, target_id, label, amount, currency, frequency, next_date, account_id),
    )
    conn.commit()
    conn.close()


def get_recurring(active_only=True):
    conn = get_connection()
    q = "SELECT * FROM recurring_operations"
    if active_only:
        q += " WHERE active = 1"
    q += " ORDER BY next_date"
    rows = conn.execute(q).fetchall()
    conn.close()
    return rows


def deactivate_recurring(rec_id):
    conn = get_connection()
    conn.execute("UPDATE recurring_operations SET active = 0 WHERE id = ?", (rec_id,))
    conn.commit()
    conn.close()


def _advance_date(d, frequency):
    dt = datetime.strptime(d, "%Y-%m-%d")
    if frequency == "daily":
        dt += timedelta(days=1)
    elif frequency == "weekly":
        dt += timedelta(weeks=1)
    else:  # monthly
        month = dt.month + 1
        year = dt.year + (1 if month > 12 else 0)
        month = 1 if month > 12 else month
        day = min(dt.day, 28)
        dt = dt.replace(year=year, month=month, day=day)
    return dt.strftime("%Y-%m-%d")


def apply_due_recurring():
    """Проверяет повторяющиеся операции и добавляет записи, если наступила дата.

    ВАЖНО про формат даты: записи сохраняются с полным форматом "YYYY-MM-DD HH:MM:SS",
    как и записи, добавленные вручную — иначе смешение форматов дат в одной колонке
    ломает разбор дат в статистике и графиках.

    ВАЖНО про время: в качестве времени операции используется момент фактического
    применения (сейчас), а не полночь запланированной даты — иначе платёж, применённый
    сегодня, не будет учитываться в статистике за периоды "Час"/"12 часов", так как по
    времени будет выглядеть случившимся в 00:00.
    """
    today = date.today().strftime("%Y-%m-%d")
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM recurring_operations WHERE active = 1 AND next_date <= ?", (today,)
    ).fetchall()
    conn.close()

    applied = 0
    for r in rows:
        dt_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        account_id = r["account_id"] if "account_id" in r.keys() else None
        if r["op_type"] == "expense":
            add_expense(r["target_id"], r["label"], r["amount"], r["currency"], dt_str, "Автоплатёж", account_id=account_id)
        else:
            add_income_entry(r["target_id"], r["amount"], r["currency"], dt_str, r["label"] or "Автоплатёж", account_id=account_id)

        new_date = _advance_date(r["next_date"], r["frequency"])
        conn = get_connection()
        conn.execute("UPDATE recurring_operations SET next_date = ? WHERE id = ?", (new_date, r["id"]))
        conn.commit()
        conn.close()
        applied += 1
    return applied


# ---------- Портфель ----------

def add_asset(asset_type, exchange, ticker, display_name, quantity, buy_price, currency):
    conn = get_connection()
    conn.execute(
        """INSERT INTO portfolio_assets
           (asset_type, exchange, ticker, display_name, quantity, buy_price, currency, date_added)
           VALUES (?,?,?,?,?,?,?,?)""",
        (asset_type, exchange, ticker, display_name, quantity, buy_price, currency,
         date.today().strftime("%Y-%m-%d")),
    )
    conn.commit()
    conn.close()


def get_assets(asset_type=None):
    conn = get_connection()
    q = "SELECT * FROM portfolio_assets"
    params = []
    if asset_type:
        q += " WHERE asset_type = ?"
        params.append(asset_type)
    q += " ORDER BY id DESC"
    rows = conn.execute(q, params).fetchall()
    conn.close()
    return rows


def delete_asset(asset_id):
    conn = get_connection()
    conn.execute("DELETE FROM portfolio_assets WHERE id = ?", (asset_id,))
    conn.commit()
    conn.close()


def update_asset(asset_id, quantity, buy_price):
    conn = get_connection()
    conn.execute(
        "UPDATE portfolio_assets SET quantity = ?, buy_price = ? WHERE id = ?",
        (quantity, buy_price, asset_id),
    )
    conn.commit()
    conn.close()


# ---------- Ценовые алерты ----------

def add_alert(asset_id, target_price, direction, currency="USD"):
    conn = get_connection()
    conn.execute(
        "INSERT INTO price_alerts (asset_id, target_price, direction, currency) VALUES (?,?,?,?)",
        (asset_id, target_price, direction, currency),
    )
    conn.commit()
    conn.close()


def get_alerts():
    conn = get_connection()
    rows = conn.execute(
        """SELECT pa.*, a.display_name, a.ticker FROM price_alerts pa
           JOIN portfolio_assets a ON pa.asset_id = a.id
           WHERE pa.triggered = 0"""
    ).fetchall()
    conn.close()
    return rows


def mark_alert_triggered(alert_id):
    conn = get_connection()
    conn.execute("UPDATE price_alerts SET triggered = 1 WHERE id = ?", (alert_id,))
    conn.commit()
    conn.close()


def delete_alert(alert_id):
    conn = get_connection()
    conn.execute("DELETE FROM price_alerts WHERE id = ?", (alert_id,))
    conn.commit()
    conn.close()


# ---------- Снимки стоимости портфеля (для графика во времени) ----------

def add_snapshot(total_value, base_currency):
    conn = get_connection()
    conn.execute(
        "INSERT INTO portfolio_snapshots (ts, total_value, base_currency) VALUES (?,?,?)",
        (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), total_value, base_currency),
    )
    conn.commit()
    conn.close()


def get_snapshots(limit=500):
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM portfolio_snapshots ORDER BY ts DESC LIMIT ?", (limit,)
    ).fetchall()
    conn.close()
    return list(reversed(rows))


# ---------- Счета ----------

def add_account(name, number, currency, initial_balance):
    conn = get_connection()
    conn.execute(
        "INSERT INTO accounts (name, number, currency, initial_balance, created_at) VALUES (?,?,?,?,?)",
        (name, number, currency, initial_balance, datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
    )
    conn.commit()
    conn.close()


def get_accounts():
    conn = get_connection()
    rows = conn.execute("SELECT * FROM accounts ORDER BY name").fetchall()
    conn.close()
    return rows


def get_account(account_id):
    conn = get_connection()
    row = conn.execute("SELECT * FROM accounts WHERE id = ?", (account_id,)).fetchone()
    conn.close()
    return row


def update_account(account_id, name, number, currency, initial_balance):
    conn = get_connection()
    conn.execute(
        "UPDATE accounts SET name = ?, number = ?, currency = ?, initial_balance = ? WHERE id = ?",
        (name, number, currency, initial_balance, account_id),
    )
    conn.commit()
    conn.close()


def delete_account(account_id):
    conn = get_connection()
    # У связанных расходов/доходов/переводов ссылка на счёт просто обнуляется — сами
    # операции не удаляются, только теряют привязку к удалённому счёту.
    conn.execute("UPDATE expenses SET account_id = NULL WHERE account_id = ?", (account_id,))
    conn.execute("UPDATE income_entries SET account_id = NULL WHERE account_id = ?", (account_id,))
    conn.execute(
        "DELETE FROM account_transfers WHERE from_account_id = ? OR to_account_id = ?",
        (account_id, account_id),
    )
    conn.execute("DELETE FROM accounts WHERE id = ?", (account_id,))
    conn.commit()
    conn.close()


# ---------- Переводы между счетами ----------

def add_transfer(from_account_id, to_account_id, amount, currency, dt, comment=""):
    conn = get_connection()
    conn.execute(
        """INSERT INTO account_transfers (from_account_id, to_account_id, amount, currency, date, comment)
           VALUES (?,?,?,?,?,?)""",
        (from_account_id, to_account_id, amount, currency, dt, comment),
    )
    conn.commit()
    conn.close()


def get_transfers(account_id=None):
    conn = get_connection()
    q = """SELECT t.*, fa.name AS from_account_name, ta.name AS to_account_name
           FROM account_transfers t
           JOIN accounts fa ON t.from_account_id = fa.id
           JOIN accounts ta ON t.to_account_id = ta.id
           WHERE 1=1"""
    params = []
    if account_id:
        q += " AND (t.from_account_id = ? OR t.to_account_id = ?)"
        params.extend([account_id, account_id])
    q += " ORDER BY t.date DESC"
    rows = conn.execute(q, params).fetchall()
    conn.close()
    return rows


def delete_transfer(transfer_id):
    conn = get_connection()
    conn.execute("DELETE FROM account_transfers WHERE id = ?", (transfer_id,))
    conn.commit()
    conn.close()


def get_account_movements(account_id):
    """Возвращает все расходы, доходы и переводы, затрагивающие данный счёт —
    используется для расчёта баланса и для истории операций по счёту."""
    conn = get_connection()
    expenses = conn.execute(
        """SELECT e.date, e.amount, e.currency, e.place AS label, c.name AS category_name
           FROM expenses e JOIN expense_categories c ON e.category_id = c.id
           WHERE e.account_id = ?""",
        (account_id,),
    ).fetchall()
    incomes = conn.execute(
        """SELECT ie.date, ie.amount, ie.currency, isub.name AS label
           FROM income_entries ie JOIN income_subsections isub ON ie.subsection_id = isub.id
           WHERE ie.account_id = ?""",
        (account_id,),
    ).fetchall()
    transfers_out = conn.execute(
        "SELECT date, amount, currency, to_account_id FROM account_transfers WHERE from_account_id = ?",
        (account_id,),
    ).fetchall()
    transfers_in = conn.execute(
        "SELECT date, amount, currency, from_account_id FROM account_transfers WHERE to_account_id = ?",
        (account_id,),
    ).fetchall()
    conn.close()
    return {
        "expenses": expenses,
        "incomes": incomes,
        "transfers_out": transfers_out,
        "transfers_in": transfers_in,
    }


def get_account_balance(account_id, convert_fn):
    """Считает текущий баланс счёта в его собственной валюте:
    начальная сумма + доходы на счёт - расходы со счёта + входящие переводы - исходящие переводы.
    convert_fn(amount, from_ccy, to_ccy) — функция конвертации (см. data_sources.convert)."""
    account = get_account(account_id)
    if not account:
        return None
    ccy = account["currency"]
    balance = account["initial_balance"]

    movements = get_account_movements(account_id)
    for e in movements["expenses"]:
        balance -= convert_fn(e["amount"], e["currency"], ccy)
    for i in movements["incomes"]:
        balance += convert_fn(i["amount"], i["currency"], ccy)
    for t in movements["transfers_in"]:
        balance += convert_fn(t["amount"], t["currency"], ccy)
    for t in movements["transfers_out"]:
        balance -= convert_fn(t["amount"], t["currency"], ccy)

    return balance
