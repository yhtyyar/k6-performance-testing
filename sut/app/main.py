"""Demo shop API: the system under test for the k6 suite."""

import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from . import db


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    db.init_db()
    yield


app = FastAPI(title="Demo Shop", lifespan=lifespan)


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class OrderItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_id: int = Field(gt=0)
    quantity: int = Field(gt=0, le=10)


class NewOrder(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[OrderItem] = Field(min_length=1, max_length=20)


def current_user(authorization: Annotated[str | None, Header()] = None) -> int:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "missing bearer token")
    with db.connect() as conn:
        row = conn.execute(
            "SELECT user_id FROM sessions WHERE token = ?", (authorization[7:],)
        ).fetchone()
    if row is None:
        raise HTTPException(401, "invalid token")
    return int(row["user_id"])


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/auth/login")
def login(creds: Credentials) -> dict[str, str]:
    with db.connect() as conn:
        row = conn.execute(
            "SELECT id, password_hash FROM users WHERE username = ?", (creds.username,)
        ).fetchone()
        if row is None or not secrets.compare_digest(
            row["password_hash"], db.hash_password(creds.password, creds.username)
        ):
            raise HTTPException(401, "bad credentials")
        token = secrets.token_hex(16)
        conn.execute("INSERT INTO sessions (token, user_id) VALUES (?, ?)", (token, row["id"]))
    return {"token": token}


@app.get("/products")
def list_products(
    q: Annotated[str | None, Query(max_length=50)] = None,
    category: Annotated[str | None, Query(max_length=20)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=10_000)] = 0,
) -> list[dict[str, object]]:
    sql = "SELECT id, name, category, price_cents, stock FROM products WHERE 1 = 1"
    args: list[object] = []
    if q:
        sql += " AND name LIKE ?"
        args.append(f"%{q}%")
    if category:
        sql += " AND category = ?"
        args.append(category)
    sql += " ORDER BY id LIMIT ? OFFSET ?"
    args += [limit, offset]
    with db.connect() as conn:
        return [dict(r) for r in conn.execute(sql, args)]


@app.get("/products/{product_id}")
def get_product(product_id: int) -> dict[str, object]:
    with db.connect() as conn:
        row = conn.execute(
            "SELECT id, name, category, price_cents, stock FROM products WHERE id = ?",
            (product_id,),
        ).fetchone()
    if row is None:
        raise HTTPException(404, "product not found")
    return dict(row)


@app.post("/orders", status_code=201)
def create_order(order: NewOrder, user_id: Annotated[int, Depends(current_user)]) -> dict[str, int]:
    with db.connect() as conn:
        total = 0
        priced: list[tuple[int, int, int]] = []
        for item in order.items:
            row = conn.execute(
                "UPDATE products SET stock = stock - ? WHERE id = ? AND stock >= ? "
                "RETURNING price_cents",
                (item.quantity, item.product_id, item.quantity),
            ).fetchone()
            if row is None:
                raise HTTPException(409, f"product {item.product_id} unavailable")
            priced.append((item.product_id, item.quantity, row["price_cents"]))
            total += item.quantity * row["price_cents"]
        order_id = int(
            conn.execute(
                "INSERT INTO orders (user_id, total_cents) VALUES (?, ?) RETURNING id",
                (user_id, total),
            ).fetchone()[0]
        )
        conn.executemany(
            "INSERT INTO order_items (order_id, product_id, quantity, price_cents) "
            "VALUES (?, ?, ?, ?)",
            [(order_id, pid, qty, price) for pid, qty, price in priced],
        )
    return {"id": order_id, "total_cents": total}


@app.get("/orders")
def list_orders(
    user_id: Annotated[int, Depends(current_user)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    before_id: Annotated[int | None, Query(gt=0, le=2**63 - 1)] = None,
) -> list[dict[str, object]]:
    """Newest orders first, keyset-paginated: pass the last id seen as before_id.

    One statement per page, so orders and their items come from the same snapshot
    (was 1 + one query per order).
    """
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT o.id, o.total_cents, o.created_at, "
            "i.product_id, i.quantity, i.price_cents "
            "FROM (SELECT id, total_cents, created_at FROM orders "
            "      WHERE user_id = ? AND id < ? ORDER BY id DESC LIMIT ?) AS o "
            "LEFT JOIN order_items AS i ON i.order_id = o.id "
            "ORDER BY o.id DESC, i.id",
            (user_id, before_id or 2**63 - 1, limit),
        ).fetchall()
    orders: dict[int, dict[str, object]] = {}
    items: dict[int, list[dict[str, int]]] = {}
    for r in rows:
        if r["id"] not in orders:
            items[r["id"]] = []
            orders[r["id"]] = {
                "id": r["id"],
                "total_cents": r["total_cents"],
                "created_at": r["created_at"],
                "items": items[r["id"]],
            }
        if r["product_id"] is not None:  # LEFT JOIN: an order always has items, but be safe
            items[r["id"]].append(
                {
                    "product_id": r["product_id"],
                    "quantity": r["quantity"],
                    "price_cents": r["price_cents"],
                }
            )
    return list(orders.values())
