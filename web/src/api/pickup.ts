import { apiClient } from './client';

/** 받기 QR을 찍은 폰에 보여줄 정보 (docs/API.md GET /api/pickup/{code}) */
export interface PickupInfo {
  device_id: string;
  device_name: string;
  waiting_count: number;
  expires_at: string;
  /** 이 우체통에 등록한 사람인지. false면 인쇄할 수 없다 */
  is_member: boolean;
}

export async function fetchPickup(code: string): Promise<PickupInfo> {
  const response = await apiClient.get<PickupInfo>(`/api/pickup/${encodeURIComponent(code)}`);
  return response.data;
}

/** 인쇄 시작. 우체통으로 보낸 편지 수를 돌려준다 */
export async function confirmPickup(code: string): Promise<number> {
  const response = await apiClient.post<{ printing: number }>(`/api/pickup/${encodeURIComponent(code)}`);
  return response.data.printing;
}
