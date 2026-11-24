import { apiClient } from './client';
import type { CreateLetterRequest, Letter, LetterListResponse } from './types';

/** POST /api/devices/{device_id}/letters: device_id 우체통에서 짝 우체통으로 편지를 보낸다. */
export async function createLetter(deviceId: string, request: CreateLetterRequest): Promise<Letter> {
  const response = await apiClient.post<Letter>(
    `/api/devices/${encodeURIComponent(deviceId)}/letters`,
    request,
  );
  return response.data;
}

/** GET /api/letters/{letter_id}: 편지 한 통과 상태 */
export async function fetchLetter(letterId: number): Promise<Letter> {
  const response = await apiClient.get<Letter>(`/api/letters/${letterId}`);
  return response.data;
}

interface FetchLettersParams {
  limit: number;
  /** 이 편지 ID보다 오래된 편지만. 첫 묶음이면 비운다. */
  before?: number;
}

/** GET /api/devices/{device_id}/letters: 이 우체통이 주고받은 편지를 최신순으로 */
export async function fetchLetters(
  deviceId: string,
  { limit, before }: FetchLettersParams,
): Promise<LetterListResponse> {
  const response = await apiClient.get<LetterListResponse>(
    `/api/devices/${encodeURIComponent(deviceId)}/letters`,
    { params: { limit, before } },
  );
  return response.data;
}
