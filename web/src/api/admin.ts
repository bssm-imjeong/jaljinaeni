import { apiClient } from './client';

/** 우체통이 3번 다시 해도 안 돼서 포기한 오류 (GET /api/admin/device-errors) */
export interface DeviceError {
  id: number;
  device_id: string;
  letter_id: number | null;
  code: string;
  detail: string | null;
  attempts: number | null;
  created_at: string;
}

export async function fetchDeviceErrors(adminToken: string, limit = 100): Promise<DeviceError[]> {
  const response = await apiClient.get<{ errors: DeviceError[] }>('/api/admin/device-errors', {
    params: { limit },
    headers: { 'X-Admin-Token': adminToken },
  });
  return response.data.errors;
}

/** 관리자 토큰 바꾸기 (PUT /api/admin/token). 성공하면 이전 토큰은 바로 못 쓴다. */
export async function changeAdminToken(adminToken: string, newToken: string): Promise<void> {
  await apiClient.put('/api/admin/token', { new_token: newToken }, { headers: { 'X-Admin-Token': adminToken } });
}

/** 우체통이 마지막으로 알려 준 스피커 상태 */
export interface DeviceSoundStatus {
  files: string[];
  playing: boolean;
  current: string | null;
  volume: number;
  error: string;
  /** 유튜브를 받는 중 */
  busy: boolean;
}

export interface SoundStatusResponse {
  connected: boolean;
  status: DeviceSoundStatus | null;
}

export type SoundCommand =
  | { action: 'youtube'; url: string }
  | { action: 'play'; name: string }
  | { action: 'stop' }
  | { action: 'volume'; volume: number }
  | { action: 'status' };

export async function fetchSoundStatus(adminToken: string, deviceId: string): Promise<SoundStatusResponse> {
  const response = await apiClient.get<SoundStatusResponse>(
    `/api/admin/devices/${encodeURIComponent(deviceId)}/sound`,
    { headers: { 'X-Admin-Token': adminToken } },
  );
  return response.data;
}

export async function sendSoundCommand(adminToken: string, deviceId: string, command: SoundCommand): Promise<void> {
  await apiClient.post(`/api/admin/devices/${encodeURIComponent(deviceId)}/sound`, command, {
    headers: { 'X-Admin-Token': adminToken },
  });
}
