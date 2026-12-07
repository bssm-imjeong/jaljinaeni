import { Inbox, Loader2, Pencil, Users } from 'lucide-react';
import { useLocation, useNavigate, useParams } from 'react-router-dom';

import type { LetterListItem, Me } from '../api/types';
import { BrandHeader } from '../components/BrandHeader';
import { Button } from '../components/Button';
import { DeviceErrorScreen } from '../components/DeviceErrorScreen';
import { FamilyTabs } from '../components/FamilyTabs';
import { AlertList, MailboxHeader, StatCell } from '../components/MailboxStatusParts';
import { MessageScreen } from '../components/MessageScreen';
import { PageLayout } from '../components/PageLayout';
import { RequireLogin } from '../components/RequireLogin';
import { useDevice } from '../hooks/useDevice';
import { useLogout } from '../hooks/useMe';
import { useStatusLetters } from '../hooks/useStatusLetters';
import { formatKoreanShortDateTime } from '../lib/koreanTime';

const STATUS_REFRESH_MS = 30_000;

/** /status/:deviceId 내 우체통 화면: QR로 등록한 내 우체통의 상태와 나한테 온 편지 */
export function StatusPage() {
  return <RequireLogin>{(me) => <MyMailboxContent me={me} />}</RequireLogin>;
}

function MyMailboxContent({ me }: { me: Me }) {
  const { deviceId = '' } = useParams();
  const navigate = useNavigate();
  const location = useLocation();
  const deviceQuery = useDevice(deviceId, STATUS_REFRESH_MS);
  // 편지 목록은 숫자 계산에만 쓴다. 못 불러오면 숫자 칸만 비워 둔다.
  const lettersQuery = useStatusLetters(deviceId);

  if (deviceQuery.isPending) {
    return (
      <MessageScreen
        icon={<Loader2 size={40} className="animate-spin" aria-hidden />}
        title="내 우체통을 확인하고 있어요"
      />
    );
  }

  if (deviceQuery.isError) {
    return <DeviceErrorScreen error={deviceQuery.error} onRetry={() => deviceQuery.refetch()} />;
  }

  const device = deviceQuery.data;
  const received = lettersQuery.data ? summarizeReceived(lettersQuery.data.letters) : null;
  // 내 우체통의 "안 읽음" 알림 문구는 보낸 사람 쪽에서 보는 말이라, 여기서는 연결 끊김만 보여준다.
  const myAlerts = device.alerts.filter((alert) => alert.type === 'offline');

  return (
    <PageLayout>
      <BrandHeader />
      <FamilyTabs deviceId={deviceId} />

      <MailboxHeader name={device.name} online={device.online} lastSeen={device.last_seen} />

      <section aria-label="나한테 온 편지" className="mb-6 rounded-card border-2 border-kraft bg-paper p-4">
        <h2 className="text-xl leading-[1.3] font-extrabold">나한테 온 편지</h2>
        <dl className="mt-4 grid grid-cols-3 gap-2">
          <StatCell label="받은 편지" value={received ? `${received.count}통` : '-'} className="bg-pink-soft" />
          <StatCell
            label="안 읽은 편지"
            value={received ? `${received.unreadCount}통` : '-'}
            className={received && received.unreadCount > 0 ? 'bg-thanks/40' : 'bg-sage/25'}
          />
          <StatCell
            label="최근 받음"
            value={received ? (received.lastAt ? formatKoreanShortDateTime(received.lastAt) : '없음') : '-'}
            className="bg-cream"
          />
        </dl>
        <Button
          variant="secondary"
          className="mt-4"
          onClick={() => navigate(`/inbox/${encodeURIComponent(deviceId)}`)}
        >
          <Inbox size={22} aria-hidden />
          편지 기록 보기
        </Button>
      </section>

      <section aria-label="나" className="mb-6 flex flex-col gap-3">
        <div className="flex items-center justify-between gap-3 rounded-card border-2 border-kraft bg-paper p-4">
          <div className="min-w-0">
            <p className="text-[13px] text-cocoa-soft">내 닉네임</p>
            <p className="truncate text-lg font-extrabold">{me.user.nickname ?? me.user.name}</p>
          </div>
          <button
            type="button"
            onClick={() => navigate(`/nickname?next=${encodeURIComponent(location.pathname)}`)}
            className="flex min-h-11 shrink-0 items-center gap-1.5 rounded-full border-2 border-kraft px-4 text-[15px] font-bold focus-visible:outline-3 focus-visible:outline-letter-pink"
          >
            <Pencil size={18} aria-hidden />
            바꾸기
          </button>
        </div>
        <Button variant="secondary" onClick={() => navigate(`/people/${encodeURIComponent(deviceId)}`)}>
          <Users size={22} aria-hidden />
          편지 주고받는 사람
        </Button>
      </section>

      <AlertList alerts={myAlerts} />
      <LogoutButton />
    </PageLayout>
  );
}

/** 최근 편지(최신순) 중 내 우체통으로 온 편지 수, 아직 안 읽은 수, 마지막으로 받은 시각 */
function summarizeReceived(letters: LetterListItem[]) {
  const receivedLetters = letters.filter((letter) => letter.direction === 'received');
  return {
    count: receivedLetters.length,
    unreadCount: receivedLetters.filter((letter) => letter.status !== 'read').length,
    lastAt: receivedLetters[0]?.created_at ?? null,
  };
}

/** 같은 폰을 다른 사람이 쓸 수 있으니 맨 아래에 로그아웃을 둔다. */
function LogoutButton() {
  const navigate = useNavigate();
  const logoutMutation = useLogout();

  return (
    <button
      type="button"
      className="mx-auto mt-10 min-h-12 px-4 text-base text-cocoa-soft underline underline-offset-4 disabled:opacity-50"
      disabled={logoutMutation.isPending}
      onClick={() => logoutMutation.mutate(undefined, { onSuccess: () => navigate('/login', { replace: true }) })}
    >
      로그아웃
    </button>
  );
}
