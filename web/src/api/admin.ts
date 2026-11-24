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
