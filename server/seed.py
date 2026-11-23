"""우체통 2대와 짝 정보를 넣는다 (docs/DB.md 초기 데이터). 여러 번 실행해도 된다.

    cd server && python seed.py
"""

from app.core.database import SessionLocal, init_db
from app.devices.model import Device

DEVICES = (
    ("mailbox-a", "할머니 우체통", "mailbox-b"),
    ("mailbox-b", "가족 우체통", "mailbox-a"),
)


def seed() -> None:
    init_db()
    with SessionLocal() as db:
        # 짝이 서로를 가리키므로 먼저 모두 넣고 나서 pair_id를 채운다.
        for device_id, name, _ in DEVICES:
            device = db.get(Device, device_id) or Device(id=device_id)
            device.name = name
            db.add(device)
        db.flush()
        for device_id, _, pair_id in DEVICES:
            db.get(Device, device_id).pair_id = pair_id
        db.commit()
    print("seeded:", ", ".join(device_id for device_id, _, _ in DEVICES))


if __name__ == "__main__":
    seed()
