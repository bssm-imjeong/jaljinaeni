"""관리자 화면: 편지를 쓴 계정 수"""

ADMIN = {"X-Admin-Token": "test-admin-token"}
URL = "/api/admin/letter-stats"


def test_counts_distinct_writers(client, login):
    assert client.get(URL, headers=ADMIN).json() == {"writers": 0, "letters": 0}

    login(name="도윤")
    client.post("/api/devices/mailbox-a/letters", json={"content": "첫 편지"})
    client.post("/api/devices/mailbox-a/letters", json={"content": "둘째 편지"})
    login(name="서연")
    client.post("/api/devices/mailbox-a/letters", json={"content": "안녕하세요"})
    login(name="하준")  # 로그인만 하고 편지는 안 씀

    assert client.get(URL, headers=ADMIN).json() == {"writers": 2, "letters": 3}


def test_only_admin_can_see(client, login):
    login()

    assert client.get(URL).status_code == 401
