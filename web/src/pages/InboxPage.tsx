import { Heart, Loader2, MailOpen, PenLine } from 'lucide-react';
import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';

import type { LetterDirection, LetterListItem } from '../api/types';
import { BrandHeader } from '../components/BrandHeader';
import { Button } from '../components/Button';
import { DeviceErrorScreen } from '../components/DeviceErrorScreen';
import { FamilyTabs } from '../components/FamilyTabs';
import { MessageScreen } from '../components/MessageScreen';
import { PageLayout } from '../components/PageLayout';
import { RequireLogin } from '../components/RequireLogin';
import { useDevice } from '../hooks/useDevice';
import { useInboxLetters } from '../hooks/useInboxLetters';
import { ownerOfMailbox } from '../lib/koreanText';
import { formatKoreanDateLabel, formatKoreanTime, toKoreanDateKey } from '../lib/koreanTime';

/** /inbox/:deviceId 편지함: 내 우체통이 상대 우체통과 주고받은 편지 타임라인 (피그마 "03 편지함", docs/SPEC.md F5) */
export function InboxPage() {
  return <RequireLogin>{() => <InboxContent />}</RequireLogin>;
}

function InboxContent() {
  const { deviceId = '' } = useParams();
  const navigate = useNavigate();
  const lettersQuery = useInboxLetters(deviceId);
  // 상대 우체통 이름은 제목과 "→ 할머니께"에만 쓴다. 못 불러와도 편지 목록은 보여준다.
  const deviceQuery = useDevice(deviceId);
  const [filter, setFilter] = useState<InboxFilter>('all');

  if (lettersQuery.isPending) {
    return (
      <MessageScreen
        icon={<Loader2 size={40} className="animate-spin" aria-hidden />}
        title="편지함을 여는 중이에요"
      />
    );
  }

  if (lettersQuery.isError) {
    return <DeviceErrorScreen error={lettersQuery.error} onRetry={() => lettersQuery.refetch()} />;
  }

  const allLetters = lettersQuery.data.pages.flatMap((page) => page.letters);
  const letters = filter === 'all' ? allLetters : allLetters.filter((letter) => letter.direction === filter);
  const pairName = deviceQuery.data?.letter_destination?.name;
  const recipientName = pairName ? ownerOfMailbox(pairName) : null;

  return (
    <PageLayout>
      <BrandHeader />
      <FamilyTabs deviceId={deviceId} />

      <h1 className="mb-4 text-2xl leading-[1.3] font-extrabold">
        {pairName ? `${pairName}과 주고받은 편지` : '주고받은 편지'}
      </h1>

      <InboxFilterTabs value={filter} onChange={setFilter} />

      {letters.length === 0 && filter !== 'all' ? (
        <p className="py-12 text-center text-base text-cocoa-soft">
          {filter === 'received' ? '아직 받은 편지가 없어요' : '아직 보낸 편지가 없어요'}
        </p>
      ) : letters.length === 0 ? (
        <div className="flex flex-1 flex-col items-center justify-center gap-3 py-12 text-center">
          <MailOpen size={48} className="text-letter-pink" aria-hidden />
          <p className="text-lg font-extrabold">아직 주고받은 편지가 없어요</p>
          <p className="text-base text-cocoa-soft">첫 편지를 보내 보세요</p>
          <Button className="mt-4" onClick={() => navigate(`/write/${encodeURIComponent(deviceId)}`)}>
            <PenLine size={22} aria-hidden />
            편지 쓰기
          </Button>
        </div>
      ) : (
        <LetterTimeline letters={letters} recipientName={recipientName} />
      )}

      {lettersQuery.hasNextPage && (
        <Button
          variant="secondary"
          className="mt-4"
          disabled={lettersQuery.isFetchingNextPage}
          onClick={() => lettersQuery.fetchNextPage()}
        >
          {lettersQuery.isFetchingNextPage ? (
            <>
              <Loader2 size={22} className="animate-spin" aria-hidden />
              불러오는 중
            </>
          ) : (
            '지난 편지 더 보기'
          )}
        </Button>
      )}
    </PageLayout>
  );
}

type InboxFilter = 'all' | LetterDirection;

const INBOX_FILTERS: { value: InboxFilter; label: string }[] = [
  { value: 'all', label: '전체' },
  { value: 'received', label: '받은 편지' },
  { value: 'sent', label: '보낸 편지' },
];

/** 전체 / 받은 편지 / 보낸 편지. 불러온 편지 안에서 고른다. 더 보려면 아래 "지난 편지 더 보기"를 누른다. */
function InboxFilterTabs({ value, onChange }: { value: InboxFilter; onChange: (filter: InboxFilter) => void }) {
  return (
    <div role="group" aria-label="편지 고르기" className="mb-4 flex gap-2">
      {INBOX_FILTERS.map((option) => {
        const isSelected = option.value === value;
        return (
          <button
            key={option.value}
            type="button"
            aria-pressed={isSelected}
            onClick={() => onChange(option.value)}
            className={`min-h-11 rounded-full border-2 px-4 text-[15px] font-bold transition-colors focus-visible:outline-3 focus-visible:outline-letter-pink ${
              isSelected ? 'border-cocoa bg-cocoa text-paper' : 'border-kraft bg-paper text-cocoa-soft'
            }`}
          >
            {option.label}
          </button>
        );
      })}
    </div>
  );
}

interface LetterTimelineProps {
  letters: LetterListItem[];
  /** 짝 우체통 받는 분 호칭 ("할머니"). 모르면 null */
  recipientName: string | null;
}

/** 날짜별로 나눠서 보여준다. 보낸 편지는 오른쪽, 받은 편지는 왼쪽 (docs/DESIGN.md). */
function LetterTimeline({ letters, recipientName }: LetterTimelineProps) {
  return (
    <ol className="flex flex-col gap-3" aria-label="주고받은 편지">
      {letters.map((letter, index) => {
        const previous = letters[index - 1];
        const isNewDay =
          previous === undefined ||
          toKoreanDateKey(previous.created_at) !== toKoreanDateKey(letter.created_at);
        return (
          <li key={letter.id} className="flex flex-col gap-3">
            {isNewDay && (
              <time dateTime={letter.created_at} className="pt-2 text-[13px] font-bold text-cocoa-soft">
                {formatKoreanDateLabel(letter.created_at)}
              </time>
            )}
            {letter.type === 'quick' ? (
              <QuickReplyBubble letter={letter} />
            ) : (
              <TextLetterBubble letter={letter} recipientName={recipientName} />
            )}
          </li>
        );
      })}
    </ol>
  );
}

// 빠른 답장 문구별 색 (docs/DESIGN.md 빠른 답장 색)
const QUICK_REPLY_STYLES: Record<string, string> = {
  고마워: 'border-thanks bg-thanks/40',
  사랑해: 'border-letter-pink bg-pink-soft',
  보고싶어: 'border-miss bg-miss/40',
};

/** 버튼 답장: 답장 색 카드에 문구를 크게 쓴다 (피그마 "할머니 · 답장 버튼 ♥ 사랑해"). */
function QuickReplyBubble({ letter }: { letter: LetterListItem }) {
  const isSent = letter.direction === 'sent';
  const senderName = ownerOfMailbox(letter.sender_name ?? '우체통');
  const style = QUICK_REPLY_STYLES[letter.content] ?? 'border-letter-pink bg-pink-soft';

  return (
    <div className={`flex ${isSent ? 'justify-end pl-12' : 'justify-start pr-12'}`}>
      <article className={`rounded-card border-2 px-4 py-3 ${style}`}>
        <p className="text-[13px] leading-[1.4] text-cocoa-soft">{senderName} · 답장 버튼</p>
        <p className="mt-1 flex items-center gap-1.5 text-2xl leading-[1.3] font-extrabold text-cocoa">
          {letter.content === '사랑해' && (
            <Heart size={22} className="fill-postbox-red text-postbox-red" aria-hidden />
          )}
          {letter.content}
        </p>
        <time dateTime={letter.created_at} className="mt-1 block text-[13px] text-cocoa-soft">
          {formatKoreanTime(letter.created_at)}
        </time>
      </article>
    </div>
  );
}

interface TextLetterBubbleProps {
  letter: LetterListItem;
  recipientName: string | null;
}

/** 웹에서 쓴 편지: 흰 종이 카드. 보낸 편지는 눌러서 편지 상태 화면으로 간다. */
function TextLetterBubble({ letter, recipientName }: TextLetterBubbleProps) {
  const isSent = letter.direction === 'sent';
  // "손자 도윤". 받는 사람을 고르지 않고 보낸 편지는 호칭 없이 이름만 쓴다.
  const senderName = [letter.sender_title, letter.sender_name ?? '알 수 없음'].filter(Boolean).join(' ');
  const toName = letter.recipient_title ?? recipientName;
  const heading = isSent && toName ? `${senderName} → ${toName}께` : senderName;

  const card = (
    <article className="rounded-card border-2 border-kraft bg-paper px-4 py-3 text-left">
      <p className="text-[13px] leading-[1.4] text-cocoa-soft">{heading}</p>
      <p className="mt-1 text-base leading-[1.6] break-words whitespace-pre-line">{letter.content}</p>
      <div className="mt-2 flex flex-wrap items-center gap-1.5">
        <time dateTime={letter.created_at} className="mr-1 text-[13px] text-cocoa-soft">
          {formatKoreanTime(letter.created_at)}
        </time>
        {/* 받은 편지는 내가 읽는 쪽이라 상태 배지를 붙이지 않는다. */}
        {isSent && <SentStatusBadges letter={letter} />}
      </div>
    </article>
  );

  return (
    <div className={`flex ${isSent ? 'justify-end pl-12' : 'justify-start pr-12'}`}>
      {isSent ? (
        <Link
          to={`/letters/${letter.id}`}
          aria-label={`보낸 편지 상태 보기: ${letter.content}`}
          className="block max-w-full rounded-card focus-visible:outline-3 focus-visible:outline-offset-2 focus-visible:outline-letter-pink"
        >
          {card}
        </Link>
      ) : (
        <div className="max-w-full">{card}</div>
      )}
    </div>
  );
}

/** 보낸 편지 배지 (피그마 "03 편지함"): 대기 중 / 인쇄됨 + 안 읽음 / 인쇄됨 + 읽음 ✓ */
function SentStatusBadges({ letter }: { letter: LetterListItem }) {
  if (letter.status === 'sent') {
    return <Badge className="bg-kraft">대기 중</Badge>;
  }
  return (
    <>
      <Badge className="bg-miss/60">인쇄됨</Badge>
      {letter.status === 'read' ? (
        <Badge className="bg-sage/60">읽음 ✓</Badge>
      ) : (
        <Badge className="bg-thanks/60">안 읽음</Badge>
      )}
    </>
  );
}

function Badge({ className, children }: { className: string; children: string }) {
  return (
    <span className={`rounded-full px-2.5 py-0.5 text-[13px] font-bold text-cocoa ${className}`}>
      {children}
    </span>
  );
}
