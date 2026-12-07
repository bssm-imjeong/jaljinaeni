import { Link2Off, Loader2 } from 'lucide-react';
import { useParams } from 'react-router-dom';

import type { PairDevice } from '../api/types';
import { BrandHeader } from '../components/BrandHeader';
import { DeviceErrorScreen } from '../components/DeviceErrorScreen';
import { FamilyTabs } from '../components/FamilyTabs';
import { AlertList, MailboxHeader, StatCell } from '../components/MailboxStatusParts';
import { MessageScreen } from '../components/MessageScreen';
import { PageLayout } from '../components/PageLayout';
import { RequireLogin } from '../components/RequireLogin';
import { useDevice } from '../hooks/useDevice';
import { useStatusLetters } from '../hooks/useStatusLetters';
import { ownerOfMailbox } from '../lib/koreanText';
import { formatKoreanShortDateTime, formatRelativeTime } from '../lib/koreanTime';
import { summarizePairActivity, type PairActivity } from '../lib/pairActivity';

// 상대 우체통이 켜져 있는지 자주 바뀌므로 30초마다 다시 확인한다.
const STATUS_REFRESH_MS = 30_000;

/** /partner/:deviceId 상대 화면: 내 우체통과 짝인 상대 우체통의 상태, 내 편지를 읽었는지, 알림 */
export function PartnerPage() {
  return <RequireLogin>{() => <PartnerContent />}</RequireLogin>;
}

function PartnerContent() {
  const { deviceId = '' } = useParams();
  const deviceQuery = useDevice(deviceId, STATUS_REFRESH_MS);
  // 편지 목록은 숫자 계산에만 쓴다. 못 불러오면 숫자 칸만 비워 두고 화면은 보여준다.
  const lettersQuery = useStatusLetters(deviceId);

  if (deviceQuery.isPending) {
    return (
      <MessageScreen
        icon={<Loader2 size={40} className="animate-spin" aria-hidden />}
        title="상대 소식을 확인하고 있어요"
      />
    );
  }

  if (deviceQuery.isError) {
    return <DeviceErrorScreen error={deviceQuery.error} onRetry={() => deviceQuery.refetch()} />;
  }

  const pair = deviceQuery.data.pair;

  return (
    <PageLayout>
      <BrandHeader />
      <FamilyTabs deviceId={deviceId} />

      {pair === null ? (
        <div className="flex flex-1 flex-col items-center justify-center gap-3 py-12 text-center">
          <Link2Off size={48} className="text-letter-pink" aria-hidden />
          <h1 className="text-xl font-extrabold">아직 상대 우체통이 연결되지 않았어요</h1>
        </div>
      ) : (
        <>
          <MailboxHeader name={pair.name} online={pair.online} lastSeen={pair.last_seen} />
          <PairCard
            pair={pair}
            activity={lettersQuery.data ? summarizePairActivity(lettersQuery.data.letters) : null}
          />
          <AlertList alerts={pair.alerts} />
        </>
      )}
    </PageLayout>
  );
}

/** 상대 카드. 내 편지를 안 읽었다는 알림이 있으면 노란 카드로 바꿔서 눈에 띄게 한다. */
function PairCard({ pair, activity }: { pair: PairDevice; activity: PairActivity | null }) {
  const ownerName = ownerOfMailbox(pair.name);
  const hasUnreadAlert = pair.alerts.some((alert) => alert.type === 'unread');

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
          label="안 읽음"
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

/** "잘 지내요 · 2시간 전 답장", "2일째 편지를 안 읽었어요" */
function describeActivity(activity: PairActivity | null, hasUnreadAlert: boolean): string {
  if (activity === null) {
    return '소식을 불러오는 중이에요';
  }
  if (hasUnreadAlert && activity.oldestUnreadPrintedAt) {
    const days = Math.floor((Date.now() - new Date(activity.oldestUnreadPrintedAt).getTime()) / 86_400_000);
    return days >= 1 ? `${days}일째 편지를 안 읽었어요` : '아직 편지를 안 읽었어요';
  }
  if (activity.lastReply) {
    return `잘 지내요 · ${formatRelativeTime(activity.lastReply.at)} 답장`;
  }
  if (activity.lastReadAt) {
    return `잘 지내요 · ${formatRelativeTime(activity.lastReadAt)} 편지 읽음`;
  }
  return '아직 주고받은 소식이 없어요';
}
