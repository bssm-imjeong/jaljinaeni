import type { ReactNode } from 'react';
import { Loader2, WifiOff } from 'lucide-react';
import { Navigate, useLocation } from 'react-router-dom';

import type { Me } from '../api/types';
import { useMe } from '../hooks/useMe';
import { Button } from './Button';
import { MessageScreen } from './MessageScreen';

interface RequireLoginProps {
  children: (me: Me) => ReactNode;
  /** 닉네임 정하기 화면만 true. 나머지 화면은 닉네임을 먼저 정하게 보낸다. */
  allowWithoutNickname?: boolean;
}

/** 로그인해야 볼 수 있는 화면을 감싼다. 로그인하지 않았으면 로그인 화면으로 보내고, 끝나면 돌아온다.
 * 닉네임을 아직 안 정했으면 닉네임 정하기 화면으로 보내고, 정하면 돌아온다. */
export function RequireLogin({ children, allowWithoutNickname = false }: RequireLoginProps) {
  const location = useLocation();
  const meQuery = useMe();

  if (meQuery.isPending) {
    return (
      <MessageScreen icon={<Loader2 size={40} className="animate-spin" aria-hidden />} title="잠시만요" />
    );
  }

  if (meQuery.isError) {
    return (
      <MessageScreen
        icon={<WifiOff size={48} aria-hidden />}
        title="서버에 연결하지 못했어요"
        description="잠시 뒤 다시 시도해 주세요"
        action={<Button onClick={() => meQuery.refetch()}>다시 시도하기</Button>}
      />
    );
  }

  if (meQuery.data === null) {
    const next = `${location.pathname}${location.search}`;
    return <Navigate to={`/login?next=${encodeURIComponent(next)}`} replace />;
  }

  if (meQuery.data.user.nickname === null && !allowWithoutNickname) {
    const next = `${location.pathname}${location.search}`;
    return <Navigate to={`/nickname?next=${encodeURIComponent(next)}`} replace />;
  }

  return <>{children(meQuery.data)}</>;
}
