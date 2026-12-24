"""SQLite storage for the demo shop. One connection per request, WAL mode."""

import hashlib
import os
import random
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

DB_PATH = os.environ.get("SHOP_DB_PATH", "shop.db")
PRODUCTS = 2_000
USERS = 100
PASSWORD = "secret-pass"  # every seeded user shares it; demo data only

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id)
);
CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    price_cents INTEGER NOT NULL,
    stock INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    total_cents INTEGER NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_orders_user ON orders(user_id);
CREATE TABLE IF NOT EXISTS order_items (
    id INTEGER PRIMARY KEY,
    order_id INTEGER NOT NULL REFERENCES orders(id),
    product_id INTEGER NOT NULL REFERENCES products(id),
    quantity INTEGER NOT NULL,
    price_cents INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_order_items_order ON order_items(order_id);
"""

CATEGORIES = ["books", "games", "music", "toys", "tools", "garden", "kitchen", "sports"]
WORDS = ["red", "blue", "smart", "classic", "mini", "pro", "eco", "retro", "turbo", "soft"]


def hash_password(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 10_000).hex()


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(reset: bool = True) -> None:
    if reset:
        for path in (DB_PATH, f"{DB_PATH}-wal", f"{DB_PATH}-shm"):
            if os.path.exists(path):
                os.remove(path)
    with connect() as conn:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.executescript(SCHEMA)
        if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]:
            return
        rnd = random.Random(42)  # noqa: S311 - deterministic demo data
        conn.executemany(
            "INSERT INTO users (username, password_hash) VALUES (?, ?)",
            [(f"user{i}", hash_password(PASSWORD, f"user{i}")) for i in range(1, USERS + 1)],
        )
        conn.executemany(
            "INSERT INTO products (name, category, price_cents, stock) VALUES (?, ?, ?, ?)",
            [
                (
                    f"{rnd.choice(WORDS)} {rnd.choice(WORDS)} item {i}",
                    rnd.choice(CATEGORIES),
                    rnd.randint(199, 19_999),
                    rnd.randint(1_000, 100_000),
                )
                for i in range(1, PRODUCTS + 1)
            ],
        )
