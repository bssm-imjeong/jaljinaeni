import { MailWarning } from 'lucide-react';

import type { DeviceAlert } from '../api/types';
import { formatKoreanDateLabel, formatKoreanTime, formatRelativeTime } from '../lib/koreanTime';

/** 상대, 내 우체통 화면 위쪽: 우체통 이름과 켜짐/꺼짐 */
export function MailboxHeader({
  name,
  online,
  lastSeen,
}: {
  name: string;
  online: boolean;
  lastSeen: string | null;
}) {
  return (
    <div className="mb-4">
      <h1 className="text-2xl leading-[1.3] font-extrabold">{name}</h1>
      <div className="mt-2 flex flex-wrap items-center gap-2" aria-live="polite">
        <span
          className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[13px] leading-none font-bold ${
            online ? 'bg-sage/30 text-cocoa' : 'bg-pink-soft text-postbox-red'
          }`}
        >
          <span aria-hidden className={`size-2 rounded-full ${online ? 'bg-sage-deep' : 'bg-postbox-red'}`} />
          {online ? '켜져 있음' : '꺼져 있음'}
        </span>
        <span className="text-[13px] text-cocoa-soft">
          {lastSeen ? `${formatRelativeTime(lastSeen)} 확인` : '아직 연결된 적 없어요'}
        </span>
      </div>
    </div>
  );
}

export function StatCell({ label, value, className }: { label: string; value: string; className: string }) {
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
export function AlertList({ alerts }: { alerts: DeviceAlert[] }) {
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
