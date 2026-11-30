import { useEffect, useRef } from 'react';
import { Loader2 } from 'lucide-react';
import { Navigate, useNavigate, useSearchParams } from 'react-router-dom';

import { MailboxIcon } from '../components/MailboxIcon';
import { PageLayout } from '../components/PageLayout';
import { useGoogleLogin, useMe } from '../hooks/useMe';
import { GOOGLE_CLIENT_ID, renderGoogleButton } from '../lib/googleIdentity';

/** 로그인한 뒤 돌아갈 주소. 다른 사이트로 보내지 않게 우리 경로(/...)만 받는다. */
function safeNextPath(next: string | null): string {
  return next && next.startsWith('/') && !next.startsWith('//') ? next : '/';
}

/** /login 구글 로그인 (피그마 "08 로그인") */
export function LoginPage() {
  const [searchParams] = useSearchParams();
  const nextPath = safeNextPath(searchParams.get('next'));
  const meQuery = useMe();

  if (meQuery.data) {
    return <Navigate to={nextPath} replace />;
  }

  return (
    <PageLayout>
      <div className="flex flex-1 flex-col items-center justify-center gap-3 text-center">
        <MailboxIcon size={96} />
        <h1 className="mt-2 font-display text-[40px] leading-none">잘지내니</h1>
        <p className="text-base text-cocoa-soft">편지로 전하는 오늘의 안부</p>

        <div className="mt-8 w-full">
          {meQuery.isPending ? (
            <Loader2 size={32} className="mx-auto animate-spin text-letter-pink" aria-label="확인하는 중" />
          ) : (
            <GoogleLoginButton nextPath={nextPath} />
          )}
        </div>

        <p className="mt-3 text-sm leading-[1.6] text-cocoa-soft">
          처음이면 구글 계정으로 바로 가입돼요.
          <br />
          이름과 사진은 구글 계정에서 가져와요.
        </p>
      </div>
    </PageLayout>
  );
}

function GoogleLoginButton({ nextPath }: { nextPath: string }) {
  const navigate = useNavigate();
  const buttonRef = useRef<HTMLDivElement>(null);
  const loginMutation = useGoogleLogin();
  const { mutate } = loginMutation;

  useEffect(() => {
    if (!GOOGLE_CLIENT_ID || !buttonRef.current) {
      return;
    }
    renderGoogleButton(buttonRef.current, (credential) =>
      mutate(credential, { onSuccess: () => navigate(nextPath, { replace: true }) }),
    ).catch(() => {
      // 스크립트를 못 받으면 아래 안내 문구가 보인다.
    });
  }, [mutate, navigate, nextPath]);

  if (!GOOGLE_CLIENT_ID) {
    return (
      <p role="alert" className="rounded-card border-2 border-postbox-red bg-paper p-4 text-base">
        구글 로그인이 아직 설정되지 않았어요 (VITE_GOOGLE_CLIENT_ID)
      </p>
    );
  }

  return (
    <div className="flex flex-col items-center gap-3">
      {/* 구글이 이 자리에 [Google로 계속하기] 버튼을 그린다. */}
      <div ref={buttonRef} className="flex min-h-11 w-full justify-center" />
      {loginMutation.isPending && (
        <p className="flex items-center gap-2 text-base text-cocoa-soft">
          <Loader2 size={20} className="animate-spin" aria-hidden />
          로그인하는 중이에요
        </p>
      )}
      {loginMutation.isError && (
        <p role="alert" className="text-base text-postbox-red">
          로그인하지 못했어요. 다시 시도해 주세요
        </p>
      )}
    </div>
  );
}
