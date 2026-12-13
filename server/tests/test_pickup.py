"""공공장소 우체통: 받기 QR로 본인 확인 뒤 인쇄 (docs/SPEC.md F11), 장치 토큰 (F8)"""

import hashlib
from datetime import datetime, timedelta, timezone

import pytest
from starlette.websockets import WebSocketDisconnect

from app.core.config import settings
from app.letters.model import Letter
from app.pickup import service as pickup_service


@pytest.fixture
def pickup_b(monkeypatch):
    """mailbox-b를 공공장소 우체통으로 둔다."""
    monkeypatch.setattr(settings, "PICKUP_DEVICES", "mailbox-b")


def _add_letter(db, content="할머니 잘 지내세요?", minutes_ago=5):
    letter = Letter(
        from_device="mailbox-a",
        to_device="mailbox-b",
        type="text",
        sender_name="도윤",
        content=content,
        created_at=datetime.now(timezone.utc) - timedelta(minutes=minutes_ago),
    )
    db.add(letter)
    db.commit()
    return letter


def _start_pickup(websocket):
    """화면의 [편지 받기]를 누르고 받은 QR 주소에서 코드를 꺼낸다."""
    websocket.send_json({"event": "pickup_start", "data": {}})
    message = websocket.receive_json()
    assert message["event"] == "pickup_code"
    return message["data"]["url"].rsplit("/", 1)[1]


def test_pickup_device_gets_waiting_count_instead_of_letter(client, login, pickup_b):
    login(devices=("mailbox-a",))
    with client.websocket_connect("/ws/device/mailbox-b") as websocket:
        response = client.post("/api/devices/mailbox-a/letters", json={"content": "할머니 잘 지내세요?"})
        message = websocket.receive_json()

    assert response.status_code == 201
    # 내용과 보낸 사람은 보내지 않는다.
    assert message == {"event": "letters_waiting", "data": {"count": 1}}


def test_pickup_device_hello_sends_waiting_count(client, db, pickup_b):
    _add_letter(db, "첫 번째", minutes_ago=5)
    _add_letter(db, "두 번째", minutes_ago=1)

    with client.websocket_connect("/ws/device/mailbox-b") as websocket:
        websocket.send_json({"event": "hello", "data": {}})
        assert websocket.receive_json()["event"] == "device_info"
        message = websocket.receive_json()

    assert message == {"event": "letters_waiting", "data": {"count": 2}}


def test_pickup_start_sends_code_url(client, pickup_b):
    with client.websocket_connect("/ws/device/mailbox-b") as websocket:
        websocket.send_json({"event": "pickup_start", "data": {}})
        message = websocket.receive_json()

    assert message["event"] == "pickup_code"
    assert message["data"]["url"].startswith(f"{settings.PUBLIC_WEB_URL}/pickup/")
    assert message["data"]["expires_at"].endswith("Z")


def test_member_prints_waiting_letters_in_order(client, db, login, pickup_b):
    older = _add_letter(db, "첫 번째", minutes_ago=5)
    newer = _add_letter(db, "두 번째", minutes_ago=1)
    login(devices=("mailbox-b",), name="할머니")

    with client.websocket_connect("/ws/device/mailbox-b") as websocket:
        code = _start_pickup(websocket)

        info = client.get(f"/api/pickup/{code}").json()
        response = client.post(f"/api/pickup/{code}")
        ok = websocket.receive_json()
        first = websocket.receive_json()
        second = websocket.receive_json()

    assert info["device_id"] == "mailbox-b"
    assert info["device_name"] == "가족 우체통"
    assert info["waiting_count"] == 2
    assert info["is_member"] is True
    assert response.status_code == 200
    assert response.json() == {"printing": 2}
    assert ok == {"event": "pickup_ok", "data": {"user_name": "할머니"}}
    assert [first["event"], second["event"]] == ["new_letter", "new_letter"]
    assert [first["data"]["id"], second["data"]["id"]] == [older.id, newer.id]


def test_printed_on_pickup_device_sends_new_waiting_count(client, db, login, pickup_b):
    letter = _add_letter(db)
    _add_letter(db, "아직 기다림", minutes_ago=1)

    with client.websocket_connect("/ws/device/mailbox-b") as websocket:
        websocket.send_json({"event": "printed", "data": {"letter_id": letter.id}})
        message = websocket.receive_json()

    assert message == {"event": "letters_waiting", "data": {"count": 1}}


def test_non_member_is_rejected_and_code_stays_valid(client, db, login, pickup_b):
    _add_letter(db)
    with client.websocket_connect("/ws/device/mailbox-b") as websocket:
        code = _start_pickup(websocket)

        login(devices=("mailbox-a",), name="지나가는사람")
        info = client.get(f"/api/pickup/{code}").json()
        rejected = client.post(f"/api/pickup/{code}")

        # 등록한 가족은 같은 QR을 이어서 쓸 수 있다.
        login(devices=("mailbox-b",), name="할머니")
        accepted = client.post(f"/api/pickup/{code}")
        assert websocket.receive_json()["event"] == "pickup_ok"
        assert websocket.receive_json()["event"] == "new_letter"

    assert info["is_member"] is False
    assert rejected.status_code == 403
    assert rejected.json() == {"detail": "이 우체통에 등록한 사람만 받을 수 있어요"}
    assert accepted.status_code == 200


def test_code_can_be_used_only_once(client, db, login, pickup_b):
    _add_letter(db)
    login(devices=("mailbox-b",))
    with client.websocket_connect("/ws/device/mailbox-b") as websocket:
        code = _start_pickup(websocket)
        assert client.post(f"/api/pickup/{code}").status_code == 200

        second = client.post(f"/api/pickup/{code}")

    assert second.status_code == 410
    assert client.get(f"/api/pickup/{code}").status_code == 410


def test_expired_code_returns_410(client, db, login, pickup_b, monkeypatch):
    monkeypatch.setattr(settings, "PICKUP_CODE_SECONDS", 0)
    _add_letter(db)
    login(devices=("mailbox-b",))
    pickup_code = pickup_service.create_code("mailbox-b")

    response = client.post(f"/api/pickup/{pickup_code.code}")

    assert response.status_code == 410
    assert response.json() == {"detail": "QR이 만료됐어요. 우체통에서 [편지 받기]를 다시 눌러 주세요"}


def test_offline_device_returns_409_and_keeps_code(client, db, login, pickup_b):
    _add_letter(db)
    login(devices=("mailbox-b",))
    pickup_code = pickup_service.create_code("mailbox-b")

    response = client.post(f"/api/pickup/{pickup_code.code}")

    assert response.status_code == 409
    assert response.json() == {"detail": "우체통이 꺼져 있어요"}
    assert client.get(f"/api/pickup/{pickup_code.code}").status_code == 200


def test_no_waiting_letters_returns_409(client, login, pickup_b):
    login(devices=("mailbox-b",))
    with client.websocket_connect("/ws/device/mailbox-b") as websocket:
        code = _start_pickup(websocket)
        response = client.post(f"/api/pickup/{code}")

    assert response.status_code == 409
    assert response.json() == {"detail": "기다리는 편지가 없어요"}


def test_new_pickup_start_invalidates_previous_code(client, login, pickup_b):
    login(devices=("mailbox-b",))
    with client.websocket_connect("/ws/device/mailbox-b") as websocket:
        first = _start_pickup(websocket)
        second = _start_pickup(websocket)

    assert first != second
    assert client.get(f"/api/pickup/{first}").status_code == 410
    assert client.get(f"/api/pickup/{second}").status_code == 200


def test_pickup_requires_login(client, pickup_b):
    pickup_code = pickup_service.create_code("mailbox-b")

    assert client.get(f"/api/pickup/{pickup_code.code}").status_code == 401
    assert client.post(f"/api/pickup/{pickup_code.code}").status_code == 401


def test_auto_device_ignores_pickup_start(client, db):
    # 공공장소 우체통이 아니면 코드를 만들지 않는다. 편지는 바로 new_letter로 간다.
    letter = _add_letter(db)
    with client.websocket_connect("/ws/device/mailbox-b") as websocket:
        websocket.send_json({"event": "pickup_start", "data": {}})
        websocket.send_json({"event": "hello", "data": {}})
        assert websocket.receive_json()["event"] == "device_info"
        message = websocket.receive_json()

    assert message["event"] == "new_letter"
    assert message["data"]["id"] == letter.id


# ---------- 장치 토큰 (F8) ----------


def _token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


@pytest.fixture
def device_tokens(monkeypatch):
    monkeypatch.setattr(settings, "DEVICE_TOKEN_HASHES", f"mailbox-b:{_token_hash('good-token')}")


@pytest.mark.parametrize(
    "headers",
    [{}, {"Authorization": "Bearer wrong-token"}, {"Authorization": "good-token"}, {"Authorization": "Bearer "}],
)
def test_missing_or_wrong_device_token_is_rejected(client, device_tokens, headers):
    with pytest.raises(WebSocketDisconnect) as error:
        with client.websocket_connect("/ws/device/mailbox-b", headers=headers) as websocket:
            websocket.receive_json()

    assert error.value.code == 1008


def test_device_not_in_token_map_is_rejected(client, device_tokens):
    with pytest.raises(WebSocketDisconnect) as error:
        with client.websocket_connect("/ws/device/mailbox-a", headers={"Authorization": "Bearer good-token"}) as ws:
            ws.receive_json()

    assert error.value.code == 1008


def test_empty_token_map_skips_check(client):
    # DEVICE_TOKEN_HASHES가 비어 있으면(개발용) 토큰 없이도 붙는다.
    with client.websocket_connect("/ws/device/mailbox-b") as websocket:
        websocket.send_json({"event": "hello", "data": {}})
        assert websocket.receive_json()["event"] == "device_info"


def test_right_device_token_connects(client, device_tokens):
    with client.websocket_connect("/ws/device/mailbox-b", headers={"Authorization": "Bearer good-token"}) as websocket:
        websocket.send_json({"event": "hello", "data": {}})
        assert websocket.receive_json()["event"] == "device_info"
