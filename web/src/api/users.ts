import { apiClient } from './client';
import type { Me } from './types';

/** PATCH /api/users/me: 내 닉네임을 정한다. */
export async function updateNickname(nickname: string): Promise<Me> {
  const response = await apiClient.patch<Me>('/api/users/me', { nickname });
  return response.data;
}
