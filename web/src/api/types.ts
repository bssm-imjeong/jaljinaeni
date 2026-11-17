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
  from_device: string;
  sender_name: string;
  content: string;
}
