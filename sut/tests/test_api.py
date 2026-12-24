from fastapi.testclient import TestClient

from app import db


def test_health(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}


def test_login_rejects_wrong_password(client: TestClient) -> None:
    r = client.post("/auth/login", json={"username": "user1", "password": "nope"})
    assert r.status_code == 401


def test_login_rejects_unknown_fields(client: TestClient) -> None:
    r = client.post("/auth/login", json={"username": "u", "password": "p", "admin": True})
    assert r.status_code == 422


def test_products_search_and_paging(client: TestClient) -> None:
    page = client.get("/products", params={"limit": 5, "offset": 10}).json()
    assert [p["id"] for p in page] == [11, 12, 13, 14, 15]
    found = client.get("/products", params={"q": "item 1999"}).json()
    assert [p["id"] for p in found] == [1999]
    books = client.get("/products", params={"category": "books", "limit": 100}).json()
    assert books and all(p["category"] == "books" for p in books)


def test_products_limit_is_bounded(client: TestClient) -> None:
    assert client.get("/products", params={"limit": 101}).status_code == 422


def test_missing_product_is_404(client: TestClient) -> None:
    assert client.get(f"/products/{db.PRODUCTS + 1}").status_code == 404


def test_orders_require_auth(client: TestClient) -> None:
    assert client.get("/orders").status_code == 401
    assert client.get("/orders", headers={"Authorization": "Bearer bad"}).status_code == 401


def test_order_roundtrip_updates_stock(client: TestClient, auth: dict[str, str]) -> None:
    before = client.get("/products/7").json()
    r = client.post("/orders", json={"items": [{"product_id": 7, "quantity": 3}]}, headers=auth)
    assert r.status_code == 201
    assert r.json()["total_cents"] == 3 * before["price_cents"]
    assert client.get("/products/7").json()["stock"] == before["stock"] - 3
    orders = client.get("/orders", headers=auth).json()
    assert orders[0]["id"] == r.json()["id"]
    assert orders[0]["items"] == [
        {"product_id": 7, "quantity": 3, "price_cents": before["price_cents"]}
    ]


def test_order_for_unknown_product_rolls_back(client: TestClient, auth: dict[str, str]) -> None:
    before = client.get("/products/1").json()["stock"]
    r = client.post(
        "/orders",
        json={"items": [{"product_id": 1, "quantity": 1}, {"product_id": 999999, "quantity": 1}]},
        headers=auth,
    )
    assert r.status_code == 409
    assert client.get("/products/1").json()["stock"] == before
    assert client.get("/orders", headers=auth).json() == []


def test_order_quantity_is_bounded(client: TestClient, auth: dict[str, str]) -> None:
    r = client.post("/orders", json={"items": [{"product_id": 1, "quantity": 11}]}, headers=auth)
    assert r.status_code == 422


def test_orders_history_is_paginated_newest_first(client: TestClient, auth: dict[str, str]) -> None:
    ids = [
        client.post(
            "/orders", json={"items": [{"product_id": i, "quantity": 1}]}, headers=auth
        ).json()["id"]
        for i in range(1, 6)
    ]
    first = client.get("/orders", params={"limit": 2}, headers=auth).json()
    assert [o["id"] for o in first] == [ids[4], ids[3]]
    assert first[0]["items"] == [
        {"product_id": 5, "quantity": 1, "price_cents": first[0]["total_cents"]}
    ]
    rest = client.get("/orders", params={"before_id": ids[3], "limit": 10}, headers=auth).json()
    assert [o["id"] for o in rest] == [ids[2], ids[1], ids[0]]
    assert client.get("/orders", params={"limit": 101}, headers=auth).status_code == 422


def test_orders_history_pages_keep_multi_item_orders_whole(
    client: TestClient, auth: dict[str, str]
) -> None:
    big = client.post(
        "/orders",
        json={"items": [{"product_id": 1, "quantity": 2}, {"product_id": 2, "quantity": 1}]},
        headers=auth,
    ).json()["id"]
    newer = client.post(
        "/orders", json={"items": [{"product_id": 3, "quantity": 1}]}, headers=auth
    ).json()["id"]
    second_page = client.get(
        "/orders", params={"before_id": newer, "limit": 1}, headers=auth
    ).json()
    assert [o["id"] for o in second_page] == [big]
    assert [(i["product_id"], i["quantity"]) for i in second_page[0]["items"]] == [(1, 2), (2, 1)]
    assert client.get("/orders", params={"before_id": big}, headers=auth).json() == []
    assert client.get("/orders", params={"before_id": 2**63}, headers=auth).status_code == 422


def test_orders_history_shows_only_own_orders(client: TestClient, auth: dict[str, str]) -> None:
    mine = client.post(
        "/orders", json={"items": [{"product_id": 1, "quantity": 1}]}, headers=auth
    ).json()["id"]
    r = client.post("/auth/login", json={"username": "user2", "password": db.PASSWORD})
    other = {"Authorization": f"Bearer {r.json()['token']}"}
    client.post("/orders", json={"items": [{"product_id": 2, "quantity": 1}]}, headers=other)
    assert [o["id"] for o in client.get("/orders", headers=auth).json()] == [mine]
    assert mine not in [o["id"] for o in client.get("/orders", headers=other).json()]
