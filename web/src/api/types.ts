// docs/API.md 의 응답 형식

export type LetterType = 'text' | 'quick';
export type LetterStatus = 'sent' | 'printed' | 'read';

/** 편지를 보낸 가족 (웹에서 보낸 편지만) */
export interface LetterSender {
  id: number;
  name: string;
}

export interface Letter {
  id: number;
  /** 편지가 나간 우체통 (웹 편지는 보낸 사람이 등록한 우체통) */
  from_device: string | null;
  /** 편지를 받은 우체통 (짝이 없을 때 버튼 답장은 null) */
  to_device: string | null;
  from_user: LetterSender | null;
  type: LetterType;
  sender_name: string | null;
  /** 받는 사람 호칭 ("할아버지"). 받는 사람을 고르지 않은 편지와 버튼 답장은 null */
  recipient_title: string | null;
  /** 받는 사람이 보낸 사람을 부르는 호칭 ("손자") */
  sender_title: string | null;
  content: string;
  status: LetterStatus;
  created_at: string;
  printed_at: string | null;
  read_at: string | null;
}

export type LetterDirection = 'sent' | 'received';

/** 편지함 항목: 내 우체통에서 나갔으면 sent, 내 우체통으로 왔으면 received */
export interface LetterListItem extends Letter {
  direction: LetterDirection;
}

export interface LetterListResponse {
  letters: LetterListItem[];
}

export interface DeviceAlert {
  id: number;
  type: 'unread' | 'offline';
  letter_id: number | null;
  message: string;
  sent_at: string;
}

/** 짝(상대) 우체통. 내 편지는 여기서 인쇄된다. */
export interface PairDevice {
  id: string;
  name: string;
  online: boolean;
  last_seen: string | null;
  last_activity_at: string | null;
  /** 상대 우체통에 붙은 알림 (내가 보낸 편지를 안 읽음, 연결 끊김) */
  alerts: DeviceAlert[];
}

/** 우체통을 같이 쓰는 어르신 (docs/DB.md residents) */
export interface Resident {
  id: number;
  name: string;
}

/** 웹에서 쓴 편지가 인쇄될 우체통 */
export interface LetterDestination {
  id: string;
  name: string;
  online: boolean;
}

export interface Device {
  id: string;
  name: string;
  /** 화면 순서대로. 정하지 않은 우체통은 빈 목록 */
  residents: Resident[];
  pair: PairDevice | null;
  /** 편지가 인쇄될 우체통. 보통은 짝, 서버가 시연 모드면 이 우체통. 없으면 편지를 보낼 수 없다 */
  letter_destination: LetterDestination | null;
  online: boolean;
  last_seen: string | null;
  alerts: DeviceAlert[];
}

/** 보낸 사람 이름은 보내지 않는다. 서버가 내 닉네임을 쓴다. */
export interface CreateLetterRequest {
  content: string;
  /** 받는 사람(내 관계). 고르면 호칭이 편지에 찍힌다. */
  relationship_id?: number;
}

/** 편지를 주고받는 상대 한 사람과의 관계. 호칭은 양쪽 다 내가 정한다. */
export interface Relationship {
  id: number;
  device_id: string;
  /** 내가 상대를 부르는 호칭 ("할아버지") */
  title_for_them: string;
  /** 상대가 나를 부르는 호칭 ("손자") */
  title_for_me: string;
  created_at: string;
}

export interface RelationshipRequest {
  title_for_them: string;
  title_for_me: string;
}

export interface User {
  id: number;
  email: string;
  /** 구글 계정 이름 */
  name: string;
  /** 직접 정한 닉네임. 아직 안 정했으면 null */
  nickname: string | null;
  picture_url: string | null;
}

/** 내가 등록한 우체통 */
export interface MyDevice {
  id: string;
  name: string;
}

/** GET /api/auth/me */
export interface Me {
  user: User;
  devices: MyDevice[];
}
