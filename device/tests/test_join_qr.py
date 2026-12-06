from io import BytesIO

from fastapi.testclient import TestClient
from PIL import Image

from agent.controller import MailboxController
from agent.local_api import create_local_api
from tests.test_local_api import ORIGIN, FakePrinter


def make_client(join_url):
    controller = MailboxController(FakePrinter())
    return TestClient(create_local_api(controller, "mailbox-a", lambda: True, (ORIGIN,), join_url=join_url))


def test_join_qr_image():
    client = make_client("https://jal.imjemin.co.kr/join/" + "a" * 43)
    assert client.get("/status").json()["join_qr"] is True
    response = client.get("/join-qr")
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert response.headers["cache-control"] == "no-store"
    image = Image.open(BytesIO(response.content))
    assert image.width == image.height == 450  # 45칸 x 10px. 화면에서는 225px로 줄여 칸마다 5px이 된다


def test_no_join_url_hides_qr():
    client = make_client(None)
    assert client.get("/status").json()["join_qr"] is False
    assert client.get("/join-qr").status_code == 404
