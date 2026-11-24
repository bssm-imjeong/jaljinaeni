import axios from 'axios';

/**
 * 우체통 파이의 에이전트 로컬 API (docs/DEVICE.md 11장).
 * 키오스크가 `/device/:deviceId?local=http://localhost:8765` 로 주소를 넘겨준다.
 */

export const DEFAULT_LOCAL_API_URL = 'http://localhost:8765';

export type QuickReply = 'thanks' | 'love' | 'miss';
/** sent: 서버로 보냄 / queued: 연결이 없어 모아 둠 / ignored: 3초 안에 또 눌러서 무시 */
export type PressResult = 'sent' | 'queued' | 'ignored';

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
  last_quick_reply: LastQuickReply | null;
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
    async pressRead(): Promise<PressResult> {
      const response = await client.post<PressResponse>('/read');
      return response.data.result;
    },
    /** "종이 넣었어요": 인쇄에 실패한 편지를 다시 인쇄한다 */
    async retryPrinter(): Promise<number> {
      const response = await client.post<{ retried: number }>('/printer/retry');
      return response.data.retried;
    },
  };
}

export type LocalApiClient = ReturnType<typeof createLocalApiClient>;
