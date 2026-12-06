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
  /** 우체통에서 온 편지(버튼 답장)만 있다 */
  from_device: string | null;
  /** 편지를 받은 우체통. 가족이 보낸 편지는 항상 있다 */
  to_device: string | null;
  from_user: LetterSender | null;
  type: LetterType;
  sender_name: string | null;
  content: string;
  status: LetterStatus;
  created_at: string;
  printed_at: string | null;
  read_at: string | null;
}

export type LetterDirection = 'sent' | 'received';

/** 편지함 항목: 조회한 우체통 기준으로 보낸 편지인지 받은 편지인지가 붙는다. */
export interface LetterListItem extends Letter {
  direction: LetterDirection;
}

export interface LetterListResponse {
  letters: LetterListItem[];
}

export interface PairDevice {
  id: string;
  name: string;
  online: boolean;
  last_seen: string | null;
  last_activity_at: string | null;
}

export interface DeviceAlert {
  id: number;
  type: 'unread' | 'offline';
  letter_id: number | null;
  message: string;
  sent_at: string;
}

/** 우체통을 같이 쓰는 어르신 (docs/DB.md residents) */
export interface Resident {
  id: number;
  name: string;
}

export interface Device {
  id: string;
  name: string;
  /** 화면 순서대로. 정하지 않은 우체통은 빈 목록 */
  residents: Resident[];
  pair: PairDevice | null;
  online: boolean;
  last_seen: string | null;
  alerts: DeviceAlert[];
}

/** 보낸 사람 이름은 보내지 않는다. 서버가 로그인한 구글 계정 이름을 쓴다. */
export interface CreateLetterRequest {
  content: string;
}

export interface User {
  id: number;
  email: string;
  name: string;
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
