"""
Простая система аккаунтов: регистрация по email/паролю и выбор места хранения данных.

Важное честное пояснение (см. также README):
Это НЕ хостинг данных на серверах Anthropic/третьих лиц — здесь нет облачного бэкенда.
"Облако" реализовано так: при регистрации вы указываете папку на своём компьютере,
где будет храниться файл данных вашего аккаунта. Если указать папку, которая сама
синхронизируется каким-то облачным клиентом (Dropbox, Google Drive, Яндекс.Диск,
OneDrive и т.п., уже установленным на вашем компьютере) — файл будет автоматически
синхронизироваться через него между вашими устройствами. Пароль хранится в виде
соленого хэша (PBKDF2-SHA256), сам пароль нигде не сохраняется.
"""

import sqlite3
import os
import hashlib
import secrets

APP_DIR = os.path.dirname(os.path.abspath(__file__))
ACCOUNTS_DB = os.path.join(APP_DIR, "accounts.db")
DEFAULT_DATA_DIR = os.path.join(APP_DIR, "data")


def _get_conn():
    conn = sqlite3.connect(ACCOUNTS_DB, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_accounts_db():
    conn = _get_conn()
    conn.execute(
        """CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT NOT NULL UNIQUE,
            salt TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            data_path TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )"""
    )
    conn.commit()
    conn.close()


def _hash_password(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), 100_000).hex()


def _safe_filename(email):
    return "".join(c if c.isalnum() or c in "@._-" else "_" for c in email.lower())


def register_user(email, password, storage_folder=None):
    email = email.strip().lower()
    if not email or "@" not in email:
        return False, "Введите корректный email"
    if len(password) < 4:
        return False, "Пароль должен быть не короче 4 символов"

    conn = _get_conn()
    existing = conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
    if existing:
        conn.close()
        return False, "Пользователь с таким email уже зарегистрирован"

    folder = storage_folder.strip() if storage_folder and storage_folder.strip() else DEFAULT_DATA_DIR
    try:
        os.makedirs(folder, exist_ok=True)
    except Exception as e:
        conn.close()
        return False, f"Не удалось создать/открыть папку для данных: {e}"

    data_path = os.path.join(folder, f"finance_{_safe_filename(email)}.db")
    salt = secrets.token_hex(16)
    pwd_hash = _hash_password(password, salt)

    conn.execute(
        "INSERT INTO users (email, salt, password_hash, data_path) VALUES (?,?,?,?)",
        (email, salt, pwd_hash, data_path),
    )
    conn.commit()
    conn.close()
    return True, data_path


def verify_user(email, password):
    email = email.strip().lower()
    conn = _get_conn()
    row = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    conn.close()
    if not row:
        return False, "Пользователь не найден"
    computed = _hash_password(password, row["salt"])
    if computed != row["password_hash"]:
        return False, "Неверный пароль"
    return True, row["data_path"]


def get_user_data_path(email):
    conn = _get_conn()
    row = conn.execute("SELECT data_path FROM users WHERE email = ?", (email.strip().lower(),)).fetchone()
    conn.close()
    return row["data_path"] if row else None


def update_storage_folder(email, new_folder):
    """Позволяет переехать в другую (например облачную) папку без потери данных."""
    email = email.strip().lower()
    conn = _get_conn()
    row = conn.execute("SELECT data_path FROM users WHERE email = ?", (email,)).fetchone()
    if not row:
        conn.close()
        return False, "Пользователь не найден"

    old_path = row["data_path"]
    os.makedirs(new_folder, exist_ok=True)
    new_path = os.path.join(new_folder, f"finance_{_safe_filename(email)}.db")

    if os.path.exists(old_path) and old_path != new_path:
        import shutil
        shutil.copy2(old_path, new_path)

    conn.execute("UPDATE users SET data_path = ? WHERE email = ?", (new_path, email))
    conn.commit()
    conn.close()
    return True, new_path
