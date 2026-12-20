import { Inbox, Loader2, MailQuestion, PenLine, WifiOff } from 'lucide-react';
import { useNavigate, useParams } from 'react-router-dom';

import { getErrorStatus } from '../api/client';
import type { Letter, LetterStatus } from '../api/types';
import { Button } from '../components/Button';
import { MailboxIcon } from '../components/MailboxIcon';
import { MessageScreen } from '../components/MessageScreen';
import { PageLayout } from '../components/PageLayout';
import { RequireLogin } from '../components/RequireLogin';
import { useDevice } from '../hooks/useDevice';
import { useLetter } from '../hooks/useLetter';
import { formatKoreanTime } from '../lib/koreanTime';

/** /letters/:letterId 편지 상태 화면 (피그마 "02 편지 보냄") */
export function LetterStatusPage() {
  return <RequireLogin>{() => <LetterStatusContent />}</RequireLogin>;
}

function LetterStatusContent() {
  const { letterId = '' } = useParams();
  const letterQuery = useLetter(Number(letterId));

  if (letterQuery.isPending) {
    // 숫자가 아닌 주소면 요청 자체를 하지 않으므로 바로 안내한다.
    if (letterQuery.fetchStatus === 'idle') {
      return <LetterNotFound />;
    }
    return (
      <MessageScreen
        icon={<Loader2 size={40} className="animate-spin" aria-hidden />}
        title="편지를 찾고 있어요"
      />
    );
  }

  if (letterQuery.isError) {
    // 다른 가족의 우체통 편지(403)도 없는 편지처럼 안내한다.
    const status = getErrorStatus(letterQuery.error);
    if (status === 404 || status === 403) {
      return <LetterNotFound />;
    }
    return (
      <MessageScreen
        icon={<WifiOff size={48} aria-hidden />}
        title="편지 정보를 불러오지 못했어요"
        description="잠시 뒤 다시 시도해 주세요"
        action={<Button onClick={() => letterQuery.refetch()}>다시 시도하기</Button>}
      />
    );
  }

  return <LetterStatus letter={letterQuery.data} />;
}

function LetterNotFound() {
  return (
    <MessageScreen
      icon={<MailQuestion size={48} aria-hidden />}
      title="편지를 찾을 수 없어요"
      description="주소를 다시 확인해 주세요"
    />
  );
}

// 상태마다 제목과 설명. {name}은 받는 우체통 이름으로 바뀐다.
const STATUS_MESSAGES: Record<LetterStatus, { title: string; description: string }> = {
  sent: {
    title: '편지를 보냈어요!',
    description: '{name}에서 곧 인쇄돼요.\n읽으시면 편지함에서 알려 드릴게요.',
  },
  printed: {
    title: '편지가 도착했어요!',
    description: '{name}에서 편지를 인쇄했어요.\n읽으시면 편지함에서 알려 드릴게요.',
  },
  read: {
    title: '편지를 읽으셨어요!',
    description: '{name}에서 편지를 읽었어요.',
  },
};

function LetterStatus({ letter }: { letter: Letter }) {
  const navigate = useNavigate();
  // 내가 보낸 편지는 내 우체통(from_device)에서 나가 짝 우체통(to_device)에서 인쇄된다.
  // 받는 우체통 이름은 내 우체통 정보의 letter_destination에서 읽는다 (시연 모드면 내 우체통). 못 불러와도 화면은 그대로 보여준다.
  const deviceId = letter.from_device ?? letter.to_device ?? '';
  const deviceQuery = useDevice(deviceId);
  const recipientName = deviceQuery.data?.letter_destination?.name ?? '받는 우체통';
  const message = STATUS_MESSAGES[letter.status];

  return (
    <PageLayout>
      <div className="flex flex-1 flex-col items-center justify-center gap-6 text-center">
        <MailboxIcon size={136} />

        <div aria-live="polite" className="flex flex-col gap-3">
          <h1 className="text-[26px] leading-[1.3] font-extrabold">{message.title}</h1>
          <p className="text-base leading-[1.6] whitespace-pre-line text-cocoa-soft">
            {message.description.replace('{name}', recipientName)}
          </p>
        </div>

        <StatusSteps letter={letter} />
      </div>

      <div className="mt-8 flex flex-col gap-3">
        {/* 피그마 "02 편지 보냄": 편지함 보기가 주요 버튼, 한 통 더 쓰기가 보조 버튼 */}
        <Button onClick={() => navigate(`/inbox/${encodeURIComponent(deviceId)}`)}>
          <Inbox size={22} aria-hidden />편지함 보기
        </Button>
        <Button
          variant="secondary"
          onClick={() => navigate(`/write/${encodeURIComponent(deviceId)}`)}
        >
          <PenLine size={22} aria-hidden />한 통 더 쓰기
        </Button>
      </div>
    </PageLayout>
  );
}

interface StatusStep {
  label: string;
  /** 이 단계까지 왔으면 시각, 진행 중이면 null */
  reachedAt: string | null;
  isActive: boolean;
  dotClassName: string;
}

/** 보냄 → 인쇄 → 읽음 3단계. 지난 단계와 진행 중인 단계는 색 점과 진한 글씨로 보여준다. */
function StatusSteps({ letter }: { letter: Letter }) {
  const isPrinted = letter.printed_at !== null;
  const isRead = letter.read_at !== null;

  const steps: StatusStep[] = [
    { label: '보냄', reachedAt: letter.created_at, isActive: true, dotClassName: 'bg-letter-pink' },
    {
      label: isPrinted ? '인쇄됨' : '인쇄 중',
      reachedAt: letter.printed_at,
      isActive: true,
      dotClassName: 'bg-miss',
    },
    { label: '읽음', reachedAt: letter.read_at, isActive: isRead, dotClassName: 'bg-sage' },
  ];

  return (
    <ol className="w-full max-w-72 rounded-card border-2 border-kraft bg-paper px-5 py-4 text-left">
      {steps.map((step) => (
        <li key={step.label} className="flex items-center gap-3 py-1.5">
          <span
            aria-hidden
            className={`size-3 shrink-0 rounded-full ${step.isActive ? step.dotClassName : 'bg-kraft'}`}
          />
          <span
            className={`flex-1 text-base ${step.isActive ? 'font-extrabold text-cocoa' : 'text-cocoa-soft'}`}
          >
            {step.label}
          </span>
          {step.reachedAt && (
            <time dateTime={step.reachedAt} className="text-[13px] text-cocoa-soft">
              {formatKoreanTime(step.reachedAt)}
            </time>
          )}
        </li>
      ))}
    </ol>
  );
}
