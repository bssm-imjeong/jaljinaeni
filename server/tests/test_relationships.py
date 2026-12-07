from app.devices.model import Device
from app.letters.model import Letter


def _create(client, title_for_them="할아버지", title_for_me="손자", device_id="mailbox-a"):
    return client.post(
        f"/api/devices/{device_id}/relationships",
        json={"title_for_them": title_for_them, "title_for_me": title_for_me},
    )


# ---------- 닉네임 ----------


def test_nickname_is_empty_until_set(client, login):
    login(name="김도윤")

    assert client.get("/api/auth/me").json()["user"]["nickname"] is None


def test_set_nickname(client, login):
    login(name="김도윤")

    response = client.patch("/api/users/me", json={"nickname": "  도윤  "})

    assert response.status_code == 200
    assert response.json()["user"]["nickname"] == "도윤"
    assert client.get("/api/auth/me").json()["user"]["nickname"] == "도윤"


def test_nickname_validation_and_login(client, login):
    assert client.patch("/api/users/me", json={"nickname": "도윤"}).status_code == 401

    login()
    assert client.patch("/api/users/me", json={"nickname": "   "}).status_code == 422
    assert client.patch("/api/users/me", json={"nickname": "가" * 21}).status_code == 422


def test_letter_uses_nickname_as_sender_name(client, login):
    login(name="김도윤")
    client.patch("/api/users/me", json={"nickname": "도윤이"})

    body = client.post("/api/devices/mailbox-a/letters", json={"content": "안녕"}).json()

    assert body["sender_name"] == "도윤이"
    # from_user에는 구글 계정 이름이 그대로 남는다.
    assert body["from_user"]["name"] == "김도윤"


# ---------- 관계 ----------


def test_create_and_list_relationships(client, login):
    login()

    first = _create(client)
    second = _create(client, "할머니", "손자")

    assert first.status_code == 201
    assert first.json()["title_for_them"] == "할아버지"
    assert first.json()["title_for_me"] == "손자"
    listed = client.get("/api/devices/mailbox-a/relationships").json()["relationships"]
    assert [r["title_for_them"] for r in listed] == ["할아버지", "할머니"]
    assert second.json()["id"] in [r["id"] for r in listed]


def test_relationships_are_only_mine(client, login):
    login(name="도윤")
    relationship_id = _create(client).json()["id"]

    login(name="민지")
    assert client.get("/api/devices/mailbox-a/relationships").json()["relationships"] == []
    assert client.delete(f"/api/relationships/{relationship_id}").status_code == 404
    assert client.put(
        f"/api/relationships/{relationship_id}", json={"title_for_them": "자기", "title_for_me": "여보"}
    ).status_code == 404


def test_duplicate_title_returns_409(client, login):
    login()
    _create(client)

    assert _create(client, "할아버지", "손녀").status_code == 409


def test_relationship_validation_and_permissions(client, db, login):
    assert _create(client).status_code == 401

    login(devices=(), name="모르는사람")
    assert _create(client).status_code == 403
    assert _create(client, device_id="mailbox-z").status_code == 404

    login()
    assert _create(client, title_for_them="  ").status_code == 422
    assert _create(client, title_for_me="가" * 11).status_code == 422


def test_update_and_delete_relationship(client, login):
    login()
    relationship_id = _create(client).json()["id"]
    _create(client, "할머니", "손자")

    updated = client.put(f"/api/relationships/{relationship_id}", json={"title_for_them": "자기", "title_for_me": "여보"})
    assert updated.status_code == 200
    assert updated.json()["title_for_them"] == "자기"

    # 이미 있는 호칭으로 바꾸면 409
    duplicate = client.put(f"/api/relationships/{relationship_id}", json={"title_for_them": "할머니", "title_for_me": "손자"})
    assert duplicate.status_code == 409

    assert client.delete(f"/api/relationships/{relationship_id}").status_code == 204
    titles = [r["title_for_them"] for r in client.get("/api/devices/mailbox-a/relationships").json()["relationships"]]
    assert titles == ["할머니"]


# ---------- 받는 사람을 골라 보내기 ----------


def test_letter_to_relationship_keeps_both_titles(client, db, login):
    login()
    client.patch("/api/users/me", json={"nickname": "도윤"})
    relationship_id = _create(client).json()["id"]

    with client.websocket_connect("/ws/device/mailbox-b") as websocket:
        websocket.send_json({"event": "heartbeat", "data": {}})
        response = client.post(
            "/api/devices/mailbox-a/letters", json={"content": "할아버지 안녕하세요", "relationship_id": relationship_id}
        )
        message = websocket.receive_json()

    assert response.status_code == 201
    body = response.json()
    assert (body["recipient_title"], body["sender_title"], body["sender_name"]) == ("할아버지", "손자", "도윤")
    assert message["data"]["recipient_title"] == "할아버지"
    assert message["data"]["sender_title"] == "손자"

    # 관계를 지워도 이미 보낸 편지의 호칭은 남는다.
    client.delete(f"/api/relationships/{relationship_id}")
    db.expire_all()
    saved = db.get(Letter, body["id"])
    assert (saved.recipient_title, saved.sender_title) == ("할아버지", "손자")


def test_letter_without_relationship_has_no_titles(client, login):
    login()

    body = client.post("/api/devices/mailbox-a/letters", json={"content": "안녕"}).json()

    assert body["recipient_title"] is None
    assert body["sender_title"] is None


def test_letter_with_someone_elses_relationship_returns_422(client, db, login):
    login(name="민지")
    others = _create(client).json()["id"]

    login(name="도윤")
    response = client.post("/api/devices/mailbox-a/letters", json={"content": "안녕", "relationship_id": others})

    assert response.status_code == 422
    assert db.query(Letter).count() == 0


def test_letter_with_relationship_of_other_device_returns_422(client, db, login):
    login(devices=("mailbox-a", "mailbox-b"))
    relationship_on_b = _create(client, device_id="mailbox-b").json()["id"]

    response = client.post(
        "/api/devices/mailbox-a/letters", json={"content": "안녕", "relationship_id": relationship_on_b}
    )

    assert response.status_code == 422
    assert db.get(Device, "mailbox-a") is not None
