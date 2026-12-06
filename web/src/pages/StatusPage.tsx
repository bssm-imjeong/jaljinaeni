import { Loader2, MailWarning } from 'lucide-react';
import { useNavigate, useParams } from 'react-router-dom';

import type { Device, DeviceAlert } from '../api/types';
import { BrandHeader } from '../components/BrandHeader';
import { DeviceErrorScreen } from '../components/DeviceErrorScreen';
import { FamilyTabs } from '../components/FamilyTabs';
import { MessageScreen } from '../components/MessageScreen';
import { PageLayout } from '../components/PageLayout';
import { RequireLogin } from '../components/RequireLogin';
import { useDevice } from '../hooks/useDevice';
import { useLogout } from '../hooks/useMe';
import { useStatusLetters } from '../hooks/useStatusLetters';
import { ownerOfMailbox } from '../lib/koreanText';
import {
  formatKoreanDateLabel,
  formatKoreanShortDateTime,
  formatKoreanTime,
  formatRelativeTime,
} from '../lib/koreanTime';
import { summarizePairActivity, type PairActivity } from '../lib/pairActivity';

/** 안부 화면에 보여줄 우체통 정보 (GET /api/devices/{id}의 우체통 자체) */
type MailboxSummary = Pick<Device, 'name' | 'online' | 'last_seen'>;

// 짝 우체통이 켜져 있는지 자주 바뀌므로 30초마다 다시 확인한다.
const STATUS_REFRESH_MS = 30_000;

/** /status/:deviceId 안부 화면: 어르신 우체통 상태와 안부 알림 (피그마 "04 안부 상태", docs/SPEC.md F6) */
export function StatusPage() {
  return <RequireLogin>{() => <StatusContent />}</RequireLogin>;
}

function StatusContent() {
  const { deviceId = '' } = useParams();
  const deviceQuery = useDevice(deviceId, STATUS_REFRESH_MS);
  // 편지 목록은 숫자 계산에만 쓴다. 못 불러오면 숫자 칸만 비워 두고 화면은 보여준다.
  const lettersQuery = useStatusLetters(deviceId);

  if (deviceQuery.isPending) {
    return (
      <MessageScreen
        icon={<Loader2 size={40} className="animate-spin" aria-hidden />}
        title="안부를 확인하고 있어요"
      />
    );
  }

  if (deviceQuery.isError) {
    return <DeviceErrorScreen error={deviceQuery.error} onRetry={() => deviceQuery.refetch()} />;
  }

  const device = deviceQuery.data;
  const activity = lettersQuery.data ? summarizePairActivity(lettersQuery.data.letters) : null;

  return (
    <PageLayout>
      <BrandHeader />
      <FamilyTabs deviceId={deviceId} />

      {/* 가족이 등록한 우체통(어르신 댁) 자체의 상태를 보여준다. */}
      <PairHeader pair={device} />
      <PairCard pair={device} activity={activity} hasUnreadAlert={hasAlert(device, 'unread')} />

      <AlertList alerts={device.alerts} />
      <LogoutButton />
    </PageLayout>
  );
}

function hasAlert(device: Device, type: DeviceAlert['type']): boolean {
  return device.alerts.some((alert) => alert.type === type);
}

function PairHeader({ pair }: { pair: MailboxSummary }) {
  return (
    <div className="mb-4">
      <h1 className="text-2xl leading-[1.3] font-extrabold">{pair.name}</h1>
      <div className="mt-2 flex flex-wrap items-center gap-2" aria-live="polite">
        <span
          className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[13px] leading-none font-bold ${
            pair.online ? 'bg-sage/30 text-cocoa' : 'bg-pink-soft text-postbox-red'
          }`}
        >
          <span
            aria-hidden
            className={`size-2 rounded-full ${pair.online ? 'bg-sage-deep' : 'bg-postbox-red'}`}
          />
          {pair.online ? '켜져 있음' : '꺼져 있음'}
        </span>
        <span className="text-[13px] text-cocoa-soft">
          {pair.last_seen ? `${formatRelativeTime(pair.last_seen)} 확인` : '아직 연결된 적 없어요'}
        </span>
      </div>
    </div>
  );
}

interface PairCardProps {
  pair: MailboxSummary;
  activity: PairActivity | null;
  hasUnreadAlert: boolean;
}

/** 받는 분 카드. 안 읽은 편지 알림이 있으면 노란 카드로 바꿔서 눈에 띄게 한다. */
function PairCard({ pair, activity, hasUnreadAlert }: PairCardProps) {
  const ownerName = ownerOfMailbox(pair.name);

  return (
    <section
      aria-label={`${ownerName} 소식`}
      className={`mb-6 rounded-card border-2 p-4 ${
        hasUnreadAlert ? 'border-thanks bg-thanks/15' : 'border-kraft bg-paper'
      }`}
    >
      <div className="flex items-center gap-3">
        <span
          aria-hidden
          className={`flex size-12 shrink-0 items-center justify-center rounded-full font-display text-xl ${
            hasUnreadAlert ? 'bg-thanks/50' : 'bg-pink-soft'
          }`}
        >
          {ownerName.at(0)}
        </span>
        <div className="min-w-0">
          <h2 className="text-xl leading-[1.3] font-extrabold">{ownerName}</h2>
          <p
            className={`text-[15px] leading-[1.4] font-bold ${
              hasUnreadAlert ? 'text-butter-deep' : 'text-sage-deep'
            }`}
          >
            {describeActivity(activity, hasUnreadAlert)}
          </p>
        </div>
      </div>

      <dl className="mt-4 grid grid-cols-3 gap-2">
        <StatCell
          label="안 읽은 편지"
          value={activity ? `${activity.unreadCount}통` : '-'}
          className={activity && activity.unreadCount > 0 ? 'bg-thanks/40' : 'bg-sage/25'}
        />
        <StatCell
          label="마지막 답장"
          value={activity ? (activity.lastReply?.content ?? '없음') : '-'}
          className="bg-pink-soft"
        />
        <StatCell
          label="마지막 읽음"
          value={
            activity ? (activity.lastReadAt ? formatKoreanShortDateTime(activity.lastReadAt) : '없음') : '-'
          }
          className="bg-cream"
        />
      </dl>
    </section>
  );
}

/** "잘 지내세요 · 2시간 전 답장", "2일째 편지를 안 읽으셨어요" */
function describeActivity(activity: PairActivity | null, hasUnreadAlert: boolean): string {
  if (activity === null) {
    return '소식을 불러오는 중이에요';
  }
  if (hasUnreadAlert && activity.oldestUnreadPrintedAt) {
    const days = Math.floor((Date.now() - new Date(activity.oldestUnreadPrintedAt).getTime()) / 86_400_000);
    return days >= 1 ? `${days}일째 편지를 안 읽으셨어요` : '아직 편지를 안 읽으셨어요';
  }
  if (activity.lastReply) {
    return `잘 지내세요 · ${formatRelativeTime(activity.lastReply.at)} 답장`;
  }
  if (activity.lastReadAt) {
    return `잘 지내세요 · ${formatRelativeTime(activity.lastReadAt)} 편지 읽음`;
  }
  return '아직 주고받은 소식이 없어요';
}

function StatCell({ label, value, className }: { label: string; value: string; className: string }) {
  return (
    <div className={`flex min-w-0 flex-col gap-1 rounded-field px-3 py-2.5 ${className}`}>
      <dt className="text-[12px] leading-[1.3] text-cocoa-soft">{label}</dt>
      <dd className="truncate text-base leading-[1.3] font-extrabold">{value}</dd>
    </div>
  );
}

// 알림 종류별 한 줄 도움말
const ALERT_TIPS: Record<DeviceAlert['type'], string> = {
  unread: '전화 한 통 어때요?',
  offline: '우체통 전원과 인터넷을 확인해 주세요',
};

/** 안부 알림: 노란 카드로 보여준다 (피그마 "04 안부 상태" 알림). */
function AlertList({ alerts }: { alerts: DeviceAlert[] }) {
  return (
    <section aria-labelledby="alerts-title">
      <h2 id="alerts-title" className="mb-3 text-base font-extrabold">
        알림
      </h2>
      {alerts.length === 0 ? (
        <p className="text-base text-cocoa-soft">지금은 알림이 없어요</p>
      ) : (
        <ul className="flex flex-col gap-3">
          {alerts.map((alert) => (
            <li
              key={alert.id}
              className="flex items-start gap-3 rounded-card border-2 border-thanks bg-thanks/15 p-4"
            >
              <MailWarning size={24} className="mt-0.5 shrink-0 text-cocoa" aria-hidden />
              <div>
                <p className="text-base leading-[1.4] font-extrabold">{alert.message}</p>
                <p className="mt-1 text-[13px] text-cocoa-soft">
                  <time dateTime={alert.sent_at}>
                    {formatKoreanDateLabel(alert.sent_at)} {formatKoreanTime(alert.sent_at)}
                  </time>
                  {' · '}
                  {ALERT_TIPS[alert.type]}
                </p>
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

/** 같은 폰을 다른 가족이 쓸 수 있으니 안부 화면 맨 아래에 로그아웃을 둔다. */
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
