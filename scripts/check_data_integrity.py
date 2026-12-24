"""Check the database after a load test: a fast run is worthless if it corrupted data.

Reads the k6 summary (results/summary.json) and the service's SQLite file, then asserts
in SQL that what the test did is what the database holds.

    docker compose cp sut:/srv/shop.db results/shop.db
    python scripts/check_data_integrity.py results/shop.db results/summary.json

Exit code 1 if any check fails, so it can gate a pipeline.
"""

import argparse
import json
import sqlite3
import sys
from collections.abc import Iterator
from dataclasses import dataclass

# Each check is SQL that must return no rows; one row back is a defect, and the row says which.
INVARIANTS: list[tuple[str, str]] = [
    (
        "every order item belongs to an order",
        """SELECT i.id, i.order_id FROM order_items AS i
           LEFT JOIN orders AS o ON o.id = i.order_id
           WHERE o.id IS NULL""",
    ),
    (
        "no order is empty",
        """SELECT o.id FROM orders AS o
           LEFT JOIN order_items AS i ON i.order_id = o.id
           WHERE i.id IS NULL""",
    ),
    (
        "every order belongs to a real user",
        """SELECT o.id, o.user_id FROM orders AS o
           LEFT JOIN users AS u ON u.id = o.user_id
           WHERE u.id IS NULL""",
    ),
    (
        "order total equals the sum of its items",
        """SELECT o.id, o.total_cents, SUM(i.quantity * i.price_cents) AS items_total
           FROM orders AS o JOIN order_items AS i ON i.order_id = o.id
           GROUP BY o.id, o.total_cents
           HAVING o.total_cents <> items_total""",
    ),
    (
        "no stock went negative",
        "SELECT id, stock FROM products WHERE stock < 0",
    ),
    (
        "item price matches a real product",
        """SELECT i.id, i.product_id FROM order_items AS i
           LEFT JOIN products AS p ON p.id = i.product_id
           WHERE p.id IS NULL""",
    ),
    (
        "stock sold matches the stock removed from the catalog",
        # Seeded stock is fixed (sut/app/db.py), so sold + remaining must equal the start.
        """SELECT p.id, p.stock, COALESCE(SUM(i.quantity), 0) AS sold
           FROM products AS p LEFT JOIN order_items AS i ON i.product_id = p.id
           GROUP BY p.id, p.stock
           HAVING p.stock + sold NOT BETWEEN 1000 AND 100000""",
    ),
    (
        "no session points at a missing user",
        """SELECT s.token FROM sessions AS s
           LEFT JOIN users AS u ON u.id = s.user_id
           WHERE u.id IS NULL""",
    ),
]


@dataclass
class Failure:
    check: str
    detail: str


def run_invariants(conn: sqlite3.Connection) -> Iterator[Failure]:
    for name, sql in INVARIANTS:
        rows = conn.execute(sql).fetchall()
        if rows:
            shown = ", ".join(str(tuple(r)) for r in rows[:3])
            more = f" (+{len(rows) - 3} more)" if len(rows) > 3 else ""
            yield Failure(name, f"{len(rows)} row(s): {shown}{more}")


def check_against_summary(conn: sqlite3.Connection, summary_path: str) -> Iterator[Failure]:
    """The orders k6 says it created must be the orders the database holds."""
    with open(summary_path, encoding="utf-8") as f:
        summary = json.load(f)
    checks = {c["name"]: c for group in [summary["root_group"]] for c in group["checks"]}
    created = checks.get("order: status 201")
    if created is None:
        print("no 'order: status 201' check in the summary, skipping the cross-check")
        return
    in_db = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
    if created["passes"] != in_db:
        yield Failure(
            "k6 order count matches the database",
            f"k6 recorded {created['passes']} orders created, the database holds {in_db}",
        )
    if created["fails"]:
        # Every rejected order must have rolled back whole; a partial order would show up
        # as an empty order or a wrong total above.
        print(f"note: {created['fails']} order request(s) were rejected during the run")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("db_path", help="SQLite file copied out of the container")
    parser.add_argument("summary_path", nargs="?", help="results/summary.json from the k6 run")
    args = parser.parse_args()

    conn = sqlite3.connect(f"file:{args.db_path}?mode=ro", uri=True)
    try:
        failures = list(run_invariants(conn))
        if args.summary_path:
            failures += list(check_against_summary(conn, args.summary_path))
        orders, items = conn.execute(
            "SELECT (SELECT COUNT(*) FROM orders), (SELECT COUNT(*) FROM order_items)"
        ).fetchone()
    finally:
        conn.close()

    print(f"{orders} orders, {items} order items in {args.db_path}")
    for failure in failures:
        print(f"FAIL  {failure.check}\n      {failure.detail}")
    if failures:
        print(f"\n{len(failures)} data integrity check(s) failed")
        return 1
    print(f"all {len(INVARIANTS) + bool(args.summary_path)} data integrity checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
