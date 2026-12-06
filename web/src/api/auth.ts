import { apiClient, getErrorStatus } from './client';
import type { Me, MyDevice } from './types';

/** GET /api/auth/me. 로그인하지 않았으면(401) null. */
export async function fetchMe(): Promise<Me | null> {
  try {
    const response = await apiClient.get<Me>('/api/auth/me');
    return response.data;
  } catch (error) {
    if (getErrorStatus(error) === 401) {
      return null;
    }
    throw error;
  }
}

/** POST /api/auth/google: 구글 로그인 버튼이 준 ID 토큰을 보내고 세션 쿠키를 받는다. */
export async function loginWithGoogle(credential: string): Promise<Me> {
  const response = await apiClient.post<Me>('/api/auth/google', { credential });
  return response.data;
}

export async function logout(): Promise<void> {
  await apiClient.post('/api/auth/logout');
}

/** POST /api/devices/join: 우체통 QR의 등록 코드로 그 우체통 가족이 된다. */
export async function joinDevice(code: string): Promise<MyDevice> {
  const response = await apiClient.post<MyDevice>('/api/devices/join', { code });
  return response.data;
}
