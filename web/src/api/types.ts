// docs/API.md 의 응답 형식

export type LetterType = 'text' | 'quick';
export type LetterStatus = 'sent' | 'printed' | 'read';

export interface Letter {
  id: number;
  from_device: string;
  to_device: string;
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

export interface Device {
  id: string;
  name: string;
  pair: PairDevice | null;
  online: boolean;
  last_seen: string | null;
  alerts: DeviceAlert[];
}

export interface CreateLetterRequest {
  sender_name: string;
  content: string;
}
