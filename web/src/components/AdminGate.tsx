import { useState, type FormEvent, type ReactNode } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Loader2, WifiOff } from 'lucide-react';
import { Link, useLocation } from 'react-router-dom';

import { fetchAdminMe, type AdminMe } from '../api/admin';
import { logout as logoutGoogle } from '../api/auth';
import { getErrorStatus } from '../api/client';
import { Button } from './Button';
import { MessageScreen } from './MessageScreen';

// 탭을 닫으면 지워지도록 sessionStorage에 둔다. 관리자 페이지 모두 같은 키를 쓴다.
const TOKEN_STORAGE_KEY = 'jaljinaeni.adminToken';

export interface AdminAuth extends AdminMe {
  /** 비상용 토큰. 구글 관리자 로그인이면 빈 문자열이다. API 함수에 그대로 넘긴다. */
  token: string;
  /** 토큰을 바꿨을 때 새 토큰으로 계속 쓴다 */
  setToken: (token: string) => void;
  logout: () => void;
}

interface AdminGateProps {
  title: string;
  children: (auth: AdminAuth) => ReactNode;
}

/**
 * 관리자 페이지를 감싼다. ADMIN_EMAILS 구글 계정으로 로그인했거나 관리자 토큰(비상용)을 넣어야 들어간다.
 * GET /api/admin/me 로 확인한다.
 */
export function AdminGate({ title, children }: AdminGateProps) {
  const [token, setTokenState] = useState(readStoredToken);
  const queryClient = useQueryClient();
  const meQuery = useQuery({
    queryKey: ['admin', 'me', token],
    queryFn: () => fetchAdminMe(token),
    retry: (failureCount, error) => getErrorStatus(error) === undefined && failureCount < 2,
  });

  function setToken(value: string) {
    storeToken(value);
    setTokenState(value);
  }

  async function logout() {
    const viaGoogle = meQuery.data?.via === 'google';
    setToken('');
    if (viaGoogle) {
      try {
        await logoutGoogle();
      } finally {
        queryClient.removeQueries({ queryKey: ['me'] });
        queryClient.removeQueries({ queryKey: ['admin'] });
      }
    }
  }

  if (meQuery.isPending) {
    return <MessageScreen icon={<Loader2 size={40} className="animate-spin" aria-hidden />} title="잠시만요" />;
  }

  if (meQuery.isError) {
    const status = getErrorStatus(meQuery.error);
    if (status === 401 || status === 503) {
      return (
        <AdminLogin
          title={title}
          problem={
            token
              ? status === 503
                ? '서버에 관리자 토큰이 설정되지 않았어요.'
                : '관리자 토큰이 맞지 않아요.'
              : undefined
          }
          onToken={setToken}
        />
      );
    }
    return (
      <MessageScreen
        icon={<WifiOff size={48} aria-hidden />}
        title="서버에 연결하지 못했어요"
        description="잠시 뒤 다시 시도해 주세요"
        action={<Button onClick={() => meQuery.refetch()}>다시 시도하기</Button>}
      />
    );
  }

  return <>{children({ ...meQuery.data, token, setToken, logout })}</>;
}

interface AdminLoginProps {
  title: string;
  problem?: string;
  onToken: (token: string) => void;
}

function AdminLogin({ title, problem, onToken }: AdminLoginProps) {
  const location = useLocation();
  const [value, setValue] = useState('');
  const next = encodeURIComponent(`${location.pathname}${location.search}`);

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    if (value.trim()) onToken(value.trim());
  };

  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col justify-center gap-5 px-5">
      <h1 className="font-display text-3xl">{title}</h1>
      <p className="text-cocoa-soft">관리자 구글 계정으로 로그인해 주세요. 관리자가 아닌 계정이면 들어갈 수 없어요.</p>
      <Link
        to={`/login?next=${next}`}
        className="flex min-h-12 items-center justify-center rounded-field bg-postbox-red px-4 font-bold text-paper"
      >
        구글로 로그인
      </Link>
      {problem && (
        <p role="alert" className="font-bold text-postbox-red">
          {problem}
        </p>
      )}
      <details className="rounded-card border-2 border-kraft bg-paper px-4 py-3">
        <summary className="cursor-pointer font-bold">비상용: 관리자 토큰으로 들어가기</summary>
        <form onSubmit={handleSubmit} className="mt-3 flex flex-col gap-3">
          <label htmlFor="admin-token" className="font-bold">
            관리자 토큰
          </label>
          <input
            id="admin-token"
            type="password"
            autoComplete="off"
            value={value}
            onChange={(event) => setValue(event.target.value)}
            className="min-h-12 rounded-field border-2 border-kraft bg-cream px-4 outline-none focus:border-letter-pink"
          />
          <Button type="submit">들어가기</Button>
        </form>
      </details>
    </main>
  );
}

function readStoredToken(): string {
  try {
    return sessionStorage.getItem(TOKEN_STORAGE_KEY) ?? '';
  } catch {
    return '';
  }
}

function storeToken(token: string) {
  try {
    if (token) sessionStorage.setItem(TOKEN_STORAGE_KEY, token);
    else sessionStorage.removeItem(TOKEN_STORAGE_KEY);
  } catch {
    // 저장소를 못 쓰는 브라우저면 이번 화면에서만 쓴다.
  }
}
