from datetime import datetime, timedelta, timezone

from app.devices.model import Device
from app.letters.model import Letter


def _now():
    return datetime.now(timezone.utc)


def _add_letter(db, from_device, to_device, letter_type="text", created_at=None, read_at=None):
    letter = Letter(
        from_device=from_device,
        to_device=to_device,
        type=letter_type,
        sender_name="도윤",
        content="안녕",
        created_at=created_at or _now(),
        printed_at=_now() if read_at else None,
        read_at=read_at,
    )
    db.add(letter)
    db.commit()
    return letter


def test_get_device_returns_device_and_pair(client, login):
    login(devices=("mailbox-b",))
    response = client.get("/api/devices/mailbox-b")

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == "mailbox-b"
    assert body["name"] == "가족 우체통"
    assert body["online"] is False
    assert body["last_seen"] is None
    assert body["alerts"] == []
    # 어르신을 정하지 않은 우체통은 빈 목록이다.
    assert body["residents"] == []
    assert body["pair"] == {
        "id": "mailbox-a",
        "name": "할머니 우체통",
        "online": False,
        "last_seen": None,
        "last_activity_at": None,
        "alerts": [],
    }


def test_get_device_unknown_returns_404(client, login):
    login()
    response = client.get("/api/devices/mailbox-z")

    assert response.status_code == 404
    assert response.json() == {"detail": "우체통을 찾을 수 없어요."}


def test_get_device_without_pair(client, db, login):
    db.add(Device(id="mailbox-c", name="짝 없는 우체통"))
    db.commit()
    login(devices=("mailbox-c",))

    response = client.get("/api/devices/mailbox-c")

    assert response.status_code == 200
    assert response.json()["pair"] is None


def test_pair_is_online_after_heartbeat(client, login):
    login(devices=("mailbox-b",))
    with client.websocket_connect("/ws/device/mailbox-a") as websocket:
        websocket.send_json({"event": "heartbeat", "data": {}})
        # heartbeat 처리가 끝난 뒤 조회하도록 한 번 더 보낸다.
        websocket.send_json({"event": "heartbeat", "data": {}})

    pair = client.get("/api/devices/mailbox-b").json()["pair"]

    assert pair["online"] is True
    assert pair["last_seen"].endswith("Z")


def test_pair_is_offline_when_heartbeat_is_old(client, db, login):
    login(devices=("mailbox-b",))
    db.get(Device, "mailbox-a").last_seen = _now() - timedelta(minutes=10)
    db.commit()

    pair = client.get("/api/devices/mailbox-b").json()["pair"]

    assert pair["online"] is False
    assert pair["last_seen"] is not None


def test_pair_last_activity_is_latest_read_or_quick_reply(client, db, login):
    login(devices=("mailbox-b",))
    read_time = _now() - timedelta(hours=2)
    quick_reply_time = _now() - timedelta(hours=1)
    _add_letter(db, "mailbox-b", "mailbox-a", read_at=read_time)
    _add_letter(db, "mailbox-a", "mailbox-b", letter_type="quick", created_at=quick_reply_time)
    # mailbox-a가 보낸 일반 편지는 활동으로 치지 않는다.
    _add_letter(db, "mailbox-a", "mailbox-b", created_at=_now())

    pair = client.get("/api/devices/mailbox-b").json()["pair"]

    assert datetime.fromisoformat(pair["last_activity_at"]) == quick_reply_time


def test_get_device_permissions(client, login):
    assert client.get("/api/devices/mailbox-a").status_code == 401

    login(devices=("mailbox-b",))
    response = client.get("/api/devices/mailbox-a")

    assert response.status_code == 403


def test_get_device_lists_residents_in_screen_order(client, db, login):
    from app.devices.model import Resident

    db.add(Resident(device_id="mailbox-a", name="이모할머니", sort_order=5))
    db.commit()
    login()

    residents = client.get("/api/devices/mailbox-a").json()["residents"]

    # seed: 할머니(0), 할아버지(1). 그 뒤에 새로 넣은 어르신
    assert [resident["name"] for resident in residents] == ["할머니", "할아버지", "이모할머니"]
    assert all(isinstance(resident["id"], int) for resident in residents)


def test_pair_alerts_show_partner_mailbox_alerts(client, db, login):
    # 상대 우체통(mailbox-a)에 붙은 알림은 내 우체통(mailbox-b) 정보의 pair.alerts로 보인다.
    from app.alerts.model import Alert

    db.add(Alert(device_id="mailbox-a", type="offline"))
    db.commit()
    login(devices=("mailbox-b",))

    body = client.get("/api/devices/mailbox-b").json()

    assert body["alerts"] == []
    [alert] = body["pair"]["alerts"]
    assert alert["type"] == "offline"
    assert alert["message"].startswith("할머니 우체통이")
