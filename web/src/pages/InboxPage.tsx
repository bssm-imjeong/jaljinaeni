import { Loader2, MailOpen, MailQuestion, PenLine, WifiOff } from 'lucide-react';
import { Link, useNavigate, useParams } from 'react-router-dom';

import { getErrorStatus } from '../api/client';
import type { LetterListItem, LetterStatus } from '../api/types';
import { BrandHeader } from '../components/BrandHeader';
import { Button } from '../components/Button';
import { MessageScreen } from '../components/MessageScreen';
import { PageLayout } from '../components/PageLayout';
import { useDevice } from '../hooks/useDevice';
import { useInboxLetters } from '../hooks/useInboxLetters';
import { formatKoreanDateLabel, formatKoreanTime, toKoreanDateKey } from '../lib/koreanTime';

/** /inbox/:deviceId 편지함: 이 우체통이 주고받은 편지 타임라인 (docs/SPEC.md F5) */
export function InboxPage() {
  const { deviceId = '' } = useParams();
  const navigate = useNavigate();
  const lettersQuery = useInboxLetters(deviceId);
  // 우체통 이름은 제목에만 쓴다. 못 불러와도 편지 목록은 보여준다.
  const deviceQuery = useDevice(deviceId);

  const goToWrite = () => navigate(`/write/${encodeURIComponent(deviceId)}`);

  if (lettersQuery.isPending) {
    return (
      <MessageScreen
        icon={<Loader2 size={40} className="animate-spin" aria-hidden />}
        title="편지함을 여는 중이에요"
      />
    );
  }

  if (lettersQuery.isError) {
    if (getErrorStatus(lettersQuery.error) === 404) {
      return (
        <MessageScreen
          icon={<MailQuestion size={48} aria-hidden />}
          title="우체통을 찾을 수 없어요"
          description="우체통의 QR 코드를 다시 찍어 주세요"
        />
      );
    }
    return (
      <MessageScreen
        icon={<WifiOff size={48} aria-hidden />}
        title="편지함을 불러오지 못했어요"
        description="잠시 뒤 다시 시도해 주세요"
        action={<Button onClick={() => lettersQuery.refetch()}>다시 시도하기</Button>}
      />
    );
  }

  const letters = lettersQuery.data.pages.flatMap((page) => page.letters);
  const pairName = deviceQuery.data?.pair?.name;

  return (
    <PageLayout>
      <BrandHeader />

      <div className="mb-5">
        <h1 className="text-2xl leading-[1.3] font-extrabold">편지함</h1>
        {pairName && (
          <p className="mt-1 text-base text-cocoa-soft">{pairName}과 주고받은 편지예요</p>
        )}
      </div>

      {letters.length === 0 ? (
        <div className="flex flex-1 flex-col items-center justify-center gap-3 py-12 text-center">
          <MailOpen size={48} className="text-letter-pink" aria-hidden />
          <p className="text-lg font-extrabold">아직 주고받은 편지가 없어요</p>
          <p className="text-base text-cocoa-soft">첫 편지를 보내 보세요</p>
        </div>
      ) : (
        <LetterTimeline letters={letters} />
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

      {/* 목록이 길어도 편지 쓰기 버튼은 화면 아래에 붙어 있게 한다. */}
      <div className="sticky bottom-0 mt-6 -mx-5 bg-cream px-5 pt-3 pb-2">
        <Button onClick={goToWrite}>
          <PenLine size={22} aria-hidden />
          편지 쓰기
        </Button>
      </div>
    </PageLayout>
  );
}

/** 날짜별로 나눠서 보여준다. 보낸 편지는 오른쪽, 받은 편지는 왼쪽 (docs/DESIGN.md). */
function LetterTimeline({ letters }: { letters: LetterListItem[] }) {
  return (
    <ol className="flex flex-col gap-3" aria-label="주고받은 편지">
      {letters.map((letter, index) => {
        const previous = letters[index - 1];
        const isNewDay =
          previous === undefined ||
          toKoreanDateKey(previous.created_at) !== toKoreanDateKey(letter.created_at);
        return (
          <li key={letter.id} className="flex flex-col gap-3">
            {isNewDay && <DateDivider isoTime={letter.created_at} />}
            <LetterBubble letter={letter} />
          </li>
        );
      })}
    </ol>
  );
}

function DateDivider({ isoTime }: { isoTime: string }) {
  return (
    <div className="flex items-center gap-3 py-1 text-[13px] font-bold text-cocoa-soft">
      <span aria-hidden className="h-px flex-1 bg-kraft" />
      <time dateTime={isoTime}>{formatKoreanDateLabel(isoTime)}</time>
      <span aria-hidden className="h-px flex-1 bg-kraft" />
    </div>
  );
}

// 빠른 답장 문구별 배경색 (docs/DESIGN.md 빠른 답장 색)
const QUICK_REPLY_BACKGROUNDS: Record<string, string> = {
  고마워: 'bg-thanks',
  사랑해: 'bg-love',
  보고싶어: 'bg-miss',
};

function LetterBubble({ letter }: { letter: LetterListItem }) {
  const isSent = letter.direction === 'sent';
  const isQuick = letter.type === 'quick';
  const senderLabel = isSent ? '보낸 편지' : `${letter.sender_name ?? '알 수 없음'}님의 편지`;

  const bubbleClassName = isQuick
    ? `${QUICK_REPLY_BACKGROUNDS[letter.content] ?? 'bg-pink-soft'} border-transparent`
    : 'border-kraft bg-paper';

  const body = (
    <article
      className={`rounded-card border-2 px-4 py-3 ${bubbleClassName} ${isSent ? 'rounded-br-sm' : 'rounded-bl-sm'}`}
    >
      <p className="text-[13px] leading-[1.4] font-bold text-cocoa-soft">
        {isQuick ? `${letter.sender_name ?? '우체통'} 버튼 답장` : senderLabel}
      </p>
      {isQuick ? (
        <p className="mt-1 font-display text-[28px] leading-[1.3]">{letter.content}</p>
      ) : (
        <p className="mt-1 text-base leading-[1.6] break-words whitespace-pre-line">{letter.content}</p>
      )}
    </article>
  );

  return (
    <div className={`flex flex-col gap-1.5 ${isSent ? 'items-end pl-10' : 'items-start pr-10'}`}>
      {/* 보낸 편지는 눌러서 편지 상태 화면으로 간다. */}
      {isSent ? (
        <Link
          to={`/letters/${letter.id}`}
          aria-label={`보낸 편지 상태 보기: ${letter.content}`}
          className="block max-w-full rounded-card focus-visible:outline-3 focus-visible:outline-offset-2 focus-visible:outline-letter-pink"
        >
          {body}
        </Link>
      ) : (
        <div className="max-w-full">{body}</div>
      )}
      <div className="flex items-center gap-2">
        <time dateTime={letter.created_at} className="text-[13px] text-cocoa-soft">
          {formatKoreanTime(letter.created_at)}
        </time>
        <StatusBadge status={letter.status} readAt={letter.read_at} />
      </div>
    </div>
  );
}

/** 상태 배지: 보냈어요(회갈색), 도착했어요(핑크), 읽었어요(핑크 채움 + 시각) (docs/DESIGN.md) */
function StatusBadge({ status, readAt }: { status: LetterStatus; readAt: string | null }) {
  if (status === 'read') {
    return (
      <span className="rounded-full bg-letter-pink px-2.5 py-0.5 text-[13px] font-bold text-cocoa">
        읽었어요{readAt && ` · ${formatKoreanTime(readAt)}`}
      </span>
    );
  }
  if (status === 'printed') {
    return (
      <span className="rounded-full border border-letter-pink px-2.5 py-0.5 text-[13px] font-bold text-cocoa">
        도착했어요
      </span>
    );
  }
  return (
    <span className="rounded-full bg-kraft px-2.5 py-0.5 text-[13px] font-bold text-cocoa-soft">
      보냈어요
    </span>
  );
}
