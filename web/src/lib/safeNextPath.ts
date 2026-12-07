/** 로그인, 닉네임 정하기 뒤에 돌아갈 주소. 다른 사이트로 보내지 않게 우리 경로(/...)만 받는다. */
export function safeNextPath(next: string | null): string {
  return next && next.startsWith('/') && !next.startsWith('//') ? next : '/';
}
