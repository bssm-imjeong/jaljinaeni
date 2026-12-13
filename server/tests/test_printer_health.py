"""프린터(맥) 끊김 알림: printer_status → 5분 넘으면 device_errors에 한 번"""

from datetime import timedelta

import pytest

from app.admin.model import DeviceError
from app.core.database import SessionLocal, utc_now
from app.devices import printer_health

ADMIN = {"X-Admin-Token": "test-admin-token"}
DOWN = {"mode": "cups", "host": "10.0.0.2", "queue": "Q", "ok": True, "reachable": False, "error": None}
UP = {**DOWN, "reachable": True}


@pytest.fixture(autouse=True)
def clear_problems():
    printer_health.clear()
    yield
    printer_health.clear()


def _errors():
    with SessionLocal() as db:
        return db.query(DeviceError).all()


def test_short_outage_is_not_recorded():
    start = utc_now()
    printer_health.update("mailbox-a", DOWN, now=start)
    with SessionLocal() as db:
        assert printer_health.check(db, now=start + timedelta(minutes=4)) == 0
    printer_health.update("mailbox-a", UP)

    assert printer_health.list_problems() == []
    assert _errors() == []


def test_long_outage_is_recorded_once():
    start = utc_now()
    printer_health.update("mailbox-a", DOWN, now=start)
    with SessionLocal() as db:
        assert printer_health.check(db, now=start + timedelta(minutes=6)) == 1
        assert printer_health.check(db, now=start + timedelta(minutes=20)) == 0

    errors = _errors()
    assert [(error.device_id, error.code) for error in errors] == [("mailbox-a", "printer_unreachable")]
    assert "10.0.0.2" in errors[0].detail


def test_failed_setup_counts_as_problem():
    printer_health.update("mailbox-b", {"mode": "cups", "ok": False, "reachable": None, "error": "lpadmin 실패"})

    [problem] = printer_health.list_problems()
    assert problem.device_id == "mailbox-b" and problem.error == "lpadmin 실패"


def test_printer_status_event_updates_admin_list(client):
    with client.websocket_connect("/ws/device/mailbox-a") as websocket:
        websocket.send_json({"event": "printer_status", "data": DOWN})
        websocket.send_json({"event": "heartbeat", "data": {}})
        # 서버가 이벤트를 처리할 때까지 다른 요청으로 기다린다
        response = client.get("/api/admin/printer-problems", headers=ADMIN)
        for _ in range(20):
            if response.json()["problems"]:
                break
            response = client.get("/api/admin/printer-problems", headers=ADMIN)
        problems = response.json()["problems"]

    assert [(problem["device_id"], problem["host"]) for problem in problems] == [("mailbox-a", "10.0.0.2")]
    # 우체통 연결이 끊기면 프린터 상태는 모른다
    assert client.get("/api/admin/printer-problems", headers=ADMIN).json() == {"problems": []}


def test_printer_problems_requires_admin_token(client):
    assert client.get("/api/admin/printer-problems").status_code == 401
