import { apiClient } from './client';
import type { Device } from './types';

export async function fetchDevice(deviceId: string): Promise<Device> {
  const response = await apiClient.get<Device>(`/api/devices/${encodeURIComponent(deviceId)}`);
  return response.data;
}
