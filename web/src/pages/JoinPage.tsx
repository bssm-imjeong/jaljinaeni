import { useCallback, useEffect, useRef, useState } from 'react';
import { CheckCircle2, Loader2, MailQuestion, WifiOff } from 'lucide-react';
import { useNavigate, useParams } from 'react-router-dom';

import { getErrorStatus } from '../api/client';
import type { Me, MyDevice } from '../api/types';
import { BrandHeader } from '../components/BrandHeader';
import { Button } from '../components/Button';
import { MessageScreen } from '../components/MessageScreen';
import { PageLayout } from '../components/PageLayout';
import { QrScanner } from '../components/QrScanner';
import { RequireLogin } from '../components/RequireLogin';
import { useJoinDevice } from '../hooks/useMe';
import { extractJoinCode } from '../lib/joinCode';

/** /join 웹 안에서 QR 찍기 (피그마 "09 내 우체통 연결") */
export function JoinScanPage() {
  return <RequireLogin>{(me) => <JoinScan me={me} />}</RequireLogin>;
}

function JoinScan({ me }: { me: Me }) {
  const navigate = useNavigate();
  const [wrongQr, setWrongQr] = useState(false);

  const handleScan = useCallback(
    (text: string) => {
      const code = extractJoinCode(text);
      if (!code) {
        setWrongQr(true);
        return false;
      }
      navigate(`/join/${encodeURIComponent(code)}`, { replace: true });
      return true;
    },
    [navigate],
  );

  return (
    <PageLayout>
      <BrandHeader />
      <h1 className="text-2xl leading-[1.3] font-extrabold">내 우체통 연결하기</h1>
      <p className="mt-1 mb-5 text-base text-cocoa-soft">우체통에 붙은 QR 코드를 찍어 주세요</p>

      <QrScanner onScan={handleScan} />

      {wrongQr && (
        <p role="alert" className="mt-3 text-base text-postbox-red">
          잘지내니 우체통 QR이 아니에요
        </p>
      )}

      <p className="mt-4 rounded-card bg-kraft/60 p-4 text-sm leading-[1.6]">
        폰 카메라 앱으로 QR을 찍어도 돼요. 로그인하면 바로 연결돼요.
      </p>

      {/* 이미 등록한 우체통이 있으면 그 우체통으로, 없으면 이전 화면으로 돌아간다. */}
      <Button
        variant="secondary"
        className="mt-6"
        onClick={() => (me.devices.length > 0 ? navigate('/') : navigate(-1))}
      >
        나중에 할게요
      </Button>
    </PageLayout>
  );
}

/** /join/:code QR로 열리는 주소. 로그인하면 바로 등록하고 완료 화면을 보여준다 (피그마 "10 연결 완료"). */
export function JoinCodePage() {
  return <RequireLogin>{(me) => <JoinWithCode me={me} />}</RequireLogin>;
}

function JoinWithCode({ me }: { me: Me }) {
  const { code = '' } = useParams();
  const navigate = useNavigate();
  const joinMutation = useJoinDevice();
  const { mutate } = joinMutation;
  const requested = useRef(false);

  useEffect(() => {
    // 화면이 다시 그려져도 등록 요청은 한 번만 보낸다.
    if (requested.current) return;
    requested.current = true;
    mutate(code);
  }, [code, mutate]);

  if (joinMutation.isSuccess) {
    return <JoinDone me={me} device={joinMutation.data} />;
  }

  if (joinMutation.isError) {
    if (getErrorStatus(joinMutation.error) === 404) {
      return (
        <MessageScreen
          icon={<MailQuestion size={48} aria-hidden />}
          title="우체통을 찾을 수 없어요"
          description="QR 코드가 바뀌었을 수 있어요. 우체통의 QR을 다시 찍어 주세요"
          action={<Button onClick={() => navigate('/join', { replace: true })}>QR 다시 찍기</Button>}
        />
      );
    }
    return (
      <MessageScreen
        icon={<WifiOff size={48} aria-hidden />}
        title="우체통을 연결하지 못했어요"
        description="잠시 뒤 다시 시도해 주세요"
        action={<Button onClick={() => mutate(code)}>다시 시도하기</Button>}
      />
    );
  }

  return (
    <MessageScreen
      icon={<Loader2 size={40} className="animate-spin" aria-hidden />}
      title="우체통을 연결하고 있어요"
    />
  );
}

function JoinDone({ me, device }: { me: Me; device: MyDevice }) {
  const navigate = useNavigate();

  return (
    <PageLayout>
      <BrandHeader />
      <div className="flex flex-1 flex-col items-center justify-center">
        <section className="w-full rounded-card border-2 border-kraft bg-paper px-6 py-8 text-center">
          <CheckCircle2 size={56} className="mx-auto fill-sage text-paper" aria-hidden />
          <h1 className="mt-4 text-2xl leading-[1.3] font-extrabold">{device.name}</h1>
          <p className="mt-2 text-base leading-[1.6] text-cocoa-soft" aria-live="polite">
            연결됐어요!
            <br />
            이제 편지를 보내면 {device.name}에서 인쇄돼요.
          </p>
          <p className="mx-auto mt-4 inline-flex max-w-full items-center gap-2 rounded-full bg-pink-soft px-3 py-1.5 text-sm">
            {me.user.picture_url ? (
              <img src={me.user.picture_url} alt="" className="size-6 rounded-full" referrerPolicy="no-referrer" />
            ) : (
              <span aria-hidden className="size-6 rounded-full bg-letter-pink" />
            )}
            <span className="truncate">
              {me.user.name} · {me.user.email}
            </span>
          </p>
        </section>
      </div>
      <Button className="mt-6" onClick={() => navigate(`/write/${encodeURIComponent(device.id)}`)}>
        편지 쓰러 가기
      </Button>
    </PageLayout>
  );
}
