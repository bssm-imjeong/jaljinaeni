import axios from 'axios';

/**
 * 우체통 파이의 에이전트 로컬 API (docs/DEVICE.md 11장).
 * 키오스크가 `/device/:deviceId?local=http://localhost:8765` 로 주소를 넘겨준다.
 */

export const DEFAULT_LOCAL_API_URL = 'http://localhost:8765';

export type QuickReply = 'thanks' | 'love' | 'miss';
/**
 * sent: 서버로 보냄 / queued: 연결이 없어 모아 둠 / ignored: 3초 안에 또 눌러서 무시
 * choosing: 어르신이 여럿이라 "누가 보내세요?"에서 고르는 중
 * no_letter: 답장할 편지가 없어서 보내지 않음 ("아직 온 편지가 없어요")
 */
export type PressResult = 'sent' | 'queued' | 'ignored' | 'choosing' | 'no_letter';

export interface UnreadLetter {
  id: number;
  type: 'text' | 'quick';
  sender_name: string;
  content: string;
  created_at: string | null;
}

export interface LastQuickReply {
  reply: QuickReply;
  pressed_at: string;
}

/** 우체통을 같이 쓰는 어르신 (서버가 에이전트에 알려 준다) */
export interface LocalResident {
  id: number;
  name: string;
}

/** "누가 보내세요?"에서 고르는 중인 답장 */
export interface PendingReply {
  reply: QuickReply;
  /** 이만큼 지나면 고르지 않은 채로 보낸다 */
  seconds_left: number;
}

export interface LocalStatus {
  device_id: string;
  connected: boolean;
  printer_ok: boolean;
  /** 마지막 인쇄가 실패했다 (종이 없음 등) */
  print_failed: boolean;
  /** 마지막 실패 이유: render_failed(편지를 이미지로 못 만듦) / paper_out / printer_offline / print_failed */
  print_error_code: string | null;
  /** 3번 다 실패해서 멈춘 편지 수. 0보다 크면 버튼을 눌러야 다시 인쇄한다 */
  gave_up_letter_count: number;
  /** 인쇄를 기다리는 편지 수 */
  waiting_letter_count: number;
  unread_letters: UnreadLetter[];
  /** file: 프린터 없이 PNG 저장(시연용, 화면에 종이 편지를 보여준다) / escpos: 감열 프린터 / cups: A4 프린터 */
  printer_mode?: 'file' | 'escpos' | 'cups';
  /** 가족 연결 QR이 있는지. 옛 에이전트는 이 값을 안 준다 */
  join_qr?: boolean;
  last_quick_reply: LastQuickReply | null;
  /** 이 우체통의 어르신. 옛 에이전트는 이 값을 안 준다 */
  residents?: LocalResident[];
  /** "누가 보내세요?"에서 고르는 중인 답장. 옛 에이전트는 이 값을 안 준다 */
  pending_reply?: PendingReply | null;
  /**
   * 공공장소 우체통 (docs/SPEC.md F11). 서버에서 본인 확인을 기다리는 편지 수.
   * 내용과 보낸 사람은 인쇄 전에 오지 않는다. 옛 에이전트는 이 값들을 안 준다
   */
  pickup_waiting_count?: number;
  /** 받기 QR 주소. 없거나 만료됐으면 null. 이미지는 pickupQrUrl() */
  pickup_url?: string | null;
  pickup_expires_at?: string | null;
  /** 받기 QR로 확인된 사람 이름 (확인 뒤 잠깐) */
  pickup_user_name?: string | null;
}

/** 스피커 소리 테스트 (/device/:deviceId/sound-test) */
export interface SoundStatus {
  files: string[];
  playing: boolean;
  current: string | null;
  volume: number;
  /** mpg123 오류 메시지. 없으면 빈 문자열 */
  error: string;
}

/** 인쇄한 편지 이미지(PNG) 주소 */
export function letterImageUrl(baseURL: string, letterId: number): string {
  return `${baseURL.replace(/\/$/, '')}/letters/${letterId}/image`;
}

/** 가족 연결 QR 이미지(PNG) 주소 */
export function joinQrUrl(baseURL: string): string {
  return `${baseURL.replace(/\/$/, '')}/join-qr`;
}

/** 받기 QR 이미지(PNG) 주소. 코드가 바뀌면 이미지도 바뀌게 주소를 붙인다 */
export function pickupQrUrl(baseURL: string, pickupUrl: string): string {
  return `${baseURL.replace(/\/$/, '')}/pickup-qr?v=${encodeURIComponent(pickupUrl.slice(-12))}`;
}

interface PressResponse {
  result: PressResult;
}

export function createLocalApiClient(baseURL: string) {
  // 에이전트는 같은 기계에 있으니 오래 기다리지 않는다.
  const client = axios.create({ baseURL, timeout: 3_000 });

  return {
    async fetchStatus(): Promise<LocalStatus> {
      const response = await client.get<LocalStatus>('/status');
      return response.data;
    },
    async pressQuickReply(reply: QuickReply): Promise<PressResult> {
      const response = await client.post<PressResponse>('/quick-reply', { reply });
      return response.data.result;
    },
    /** "누가 보내세요?"에서 고른 어르신으로 답장을 보낸다. null이면 우리 집(우체통 이름) */
    async chooseReplySender(residentId: number | null): Promise<PressResult> {
      const response = await client.post<PressResponse>('/quick-reply/sender', { resident_id: residentId });
      return response.data.result;
    },
    async pressRead(): Promise<PressResult> {
      const response = await client.post<PressResponse>('/read');
      return response.data.result;
    },
    /** 공공장소 우체통 [편지 받기]: 서버에 받기 QR을 달라고 한다. 연결이 없으면 false */
    async startPickup(): Promise<boolean> {
      const response = await client.post<{ requested: boolean }>('/pickup');
      return response.data.requested;
    },
    /** "종이 넣었어요": 인쇄에 실패한 편지를 다시 인쇄한다 */
    async retryPrinter(): Promise<number> {
      const response = await client.post<{ retried: number }>('/printer/retry');
      return response.data.retried;
    },
    async fetchSound(): Promise<SoundStatus> {
      return (await client.get<SoundStatus>('/sound')).data;
    },
    async uploadSound(file: File): Promise<SoundStatus> {
      const response = await client.post<SoundStatus>('/sound/upload', file, {
        params: { name: file.name },
        headers: { 'Content-Type': 'audio/mpeg' },
        timeout: 60_000,
      });
      return response.data;
    },
    /** 유튜브 링크를 파이에서 mp3로 받아 바로 튼다. 받는 데 시간이 걸린다 */
    async playYoutube(url: string): Promise<SoundStatus> {
      return (await client.post<SoundStatus>('/sound/youtube', { url }, { timeout: 300_000 })).data;
    },
    async playSound(name: string): Promise<SoundStatus> {
      return (await client.post<SoundStatus>('/sound/play', null, { params: { name } })).data;
    },
    async stopSound(): Promise<SoundStatus> {
      return (await client.post<SoundStatus>('/sound/stop')).data;
    },
    async setSoundVolume(v: number): Promise<SoundStatus> {
      return (await client.post<SoundStatus>('/sound/volume', null, { params: { v } })).data;
    },
  };
}

export type LocalApiClient = ReturnType<typeof createLocalApiClient>;
