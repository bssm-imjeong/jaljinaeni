import axios from 'axios';

export const apiClient = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL,
  timeout: 10_000,
  // 로그인 세션 쿠키(jal_session)를 같이 보낸다. 개발 때는 웹(5173)과 서버(8000) 주소가 달라서 필요하다.
  withCredentials: true,
});

/** 서버가 준 상태 코드. 네트워크 오류면 undefined. */
export function getErrorStatus(error: unknown): number | undefined {
  return axios.isAxiosError(error) ? error.response?.status : undefined;
}

// 로그인 안 함(401), 권한 없음(403), 없음(404)은 다시 해도 같으므로 바로 안내 화면을 보여준다.
const NO_RETRY_STATUSES = new Set([401, 403, 404]);

/** TanStack Query retry: 네트워크나 서버 오류만 두 번까지 다시 시도한다. */
export function retryUnlessClientError(failureCount: number, error: unknown): boolean {
  const status = getErrorStatus(error);
  return !(status !== undefined && NO_RETRY_STATUSES.has(status)) && failureCount < 2;
}
