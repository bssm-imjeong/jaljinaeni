"""우체통 2대, 짝 정보, 어르신을 넣는다 (docs/DB.md 초기 데이터). 여러 번 실행해도 된다.

    cd server && python seed.py
"""

from app.core.database import SessionLocal, init_db
from app.devices.model import Device, Resident, generate_join_code

DEVICES = (
    ("mailbox-a", "할머니 우체통", "mailbox-b"),
    ("mailbox-b", "가족 우체통", "mailbox-a"),
)
# 우체통마다 같이 쓰는 어르신 (화면 순서). 시연 데이터다
RESIDENTS = {
    "mailbox-a": ("할머니", "할아버지"),
}


def seed() -> None:
    init_db()
    with SessionLocal() as db:
        # 짝이 서로를 가리키므로 먼저 모두 넣고 나서 pair_id를 채운다.
        for device_id, name, _ in DEVICES:
            device = db.get(Device, device_id) or Device(id=device_id)
            device.name = name
            # 등록 코드가 없는 우체통(로그인 기능 전에 만든 것)은 새로 만든다.
            if device.join_code is None:
                device.join_code = generate_join_code()
            db.add(device)
        db.flush()
        for device_id, _, pair_id in DEVICES:
            db.get(Device, device_id).pair_id = pair_id
        # 이미 있는 어르신은 그대로 두고 없는 이름만 넣는다.
        for device_id, names in RESIDENTS.items():
            existing = {resident.name for resident in db.query(Resident).filter_by(device_id=device_id)}
            for order, name in enumerate(names):
                if name not in existing:
                    db.add(Resident(device_id=device_id, name=name, sort_order=order))
        db.commit()
    print("seeded:", ", ".join(device_id for device_id, _, _ in DEVICES))


def print_join_codes() -> None:
    """우체통 QR에 넣을 등록 코드를 보여준다. 관리자 페이지에 재발급 기능이 생기기 전까지 이걸로 QR을 만든다."""
    with SessionLocal() as db:
        for device in db.query(Device).order_by(Device.id):
            print(f"{device.id}: /join/{device.join_code}")


if __name__ == "__main__":
    seed()
    print_join_codes()
