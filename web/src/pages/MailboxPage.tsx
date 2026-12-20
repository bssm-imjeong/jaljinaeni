import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react';
import { isAxiosError } from 'axios';
import { Heart, Loader2, MailWarning, ScrollText } from 'lucide-react';
import { Link, useLocation, useParams, useSearchParams } from 'react-router-dom';

import {
  DEFAULT_LOCAL_API_URL,
  joinQrUrl,
  letterImageUrl,
  pickupQrUrl,
  type LastQuickReply,
  type LocalResident,
  type LocalStatus,
  type PendingReply,
  type PressResult,
  type QuickReply,
  type UnreadLetter,
} from '../api/localDevice';
import { MailboxIcon } from '../components/MailboxIcon';
import { useDevice } from '../hooks/useDevice';
import { useLocalStatus, useMailboxPress, useStartPickup, type MailboxPress } from '../hooks/useLocalDevice';
import { callName, ownerOfMailbox, withSubject } from '../lib/koreanText';
import { clockFormat, dateWithWeekdayFormat, relativeDateTime, relativeDay } from '../lib/mailboxTime';

/**
 * /device/:deviceId 우체통 화면 (라즈베리파이 7인치 세로 600×1024 키오스크)
 * 피그마 "우체통 화면" A~D 프레임을 따른다.
 *
 * - A 평소: 큰 시계, "새 편지가 없어요", 가족 연결 QR (에이전트에 JOIN_URL이 있을 때)
 * - B 편지 왔어요: 편지 내용, 다 읽었어요, 답장 버튼 3개
 * - C 답장 보냈어요: 10초 뒤 자동으로 처음 화면
 * - D 종이가 다 떨어졌어요: 종이 넣었어요. 실패 이유(print_error_code)가 paper_out일 때만 이 문구를 쓰고,
 *   프린터 연결이 안 되거나(printer_offline) 그 밖의 인쇄 실패는 "프린터와 연결이 안 돼요" / "인쇄가 안 됐어요"로 바꿔 보여준다
 * - E 누가 보내세요?: 어르신이 2명 이상일 때 답장 버튼(화면·아케이드)을 누르면 이름 버튼이 뜬다.
 *   10초 안에 안 고르면 에이전트가 우체통 이름으로 보내고, 이 화면은 C로 넘어간다
 * - 편지 받기 (공공장소 우체통, docs/SPEC.md F11): "편지 N통이 기다려요"와 [편지 받기].
 *   누르면 받기 QR이 뜨고, 등록한 사람이 폰으로 확인하면 인쇄된다. 인쇄 전에는 보낸 사람과 내용을 보여주지 않는다
 * - 편지를 준비하지 못했어요: 편지를 이미지로 못 만들었을 때 (폰트 없음 등). 피그마에는 없는 화면이라 D 모양을 따른다
 * (F "누가 읽으셨어요?"는 아직 없다)
 *
 * 버튼은 파이의 에이전트 로컬 API(?local=)로 보내고, 에이전트가 서버로 전한다.
 */
export function MailboxPage() {
  const { deviceId = '' } = useParams();
  const [searchParams] = useSearchParams();
  const localApiUrl = searchParams.get('local') || DEFAULT_LOCAL_API_URL;

  const statusQuery = useLocalStatus(localApiUrl);
  const pressMutation = useMailboxPress(localApiUrl);
  const pickupMutation = useStartPickup(localApiUrl);
  // 우체통 이름은 서버에서 가져온다. 못 가져와도 화면은 그대로 쓴다.
  const deviceQuery = useDevice(deviceId);
  const mailboxName = deviceQuery.data?.name ?? '우리 집 우체통';
  const pairName = deviceQuery.data?.pair?.name ?? '가족 우체통';

  const [sentReply, setSentReply] = useState<SentReply | null>(null);
  const [pressFailed, setPressFailed] = useState(false);
  // 답장할 편지가 없을 때 답장을 누르면 "아직 온 편지가 없어요"를 잠깐 보여준다
  const [noLetterNotice, setNoLetterNotice] = useState(false);
  useEffect(() => {
    if (!noLetterNotice) return;
    const timer = window.setTimeout(() => setNoLetterNotice(false), NO_LETTER_NOTICE_MS);
    return () => window.clearTimeout(timer);
  }, [noLetterNotice]);
  // 상태를 2초마다 다시 받아 화면이 다시 그려져도 C 화면의 10초 타이머가 처음부터 다시 시작되지 않게 고정한다.
  const closeSentReply = useCallback(() => setSentReply(null), []);

  // 답장을 누르면 안 읽은 편지가 비워지므로, 답장 받을 사람을 알려고 마지막으로 본 편지를 기억해 둔다.
  // 아케이드 버튼으로 눌러도 E·C 화면에 받는 사람을 보여줄 수 있다.
  const lastLetterRef = useRef<UnreadLetter | null>(null);
  const latestUnread = statusQuery.data?.unread_letters.at(-1) ?? null;
  useEffect(() => {
    if (latestUnread) lastLetterRef.current = latestUnread;
  }, [latestUnread]);

  const makeSentReply = useCallback(
    (reply: QuickReply, queued: boolean, fromName: string | null): SentReply => {
      const letter = lastLetterRef.current;
      // 웹 편지면 보낸 사람에게, 버튼 답장이면 짝 우체통에게 답장한 것이다.
      const to = letter?.type === 'text' && letter.sender_name ? letter.sender_name : null;
      return { reply, to, pairName, queued, fromName };
    },
    [pairName],
  );

  // "누가 보내세요?"를 고르지 않아 10초 뒤 에이전트가 보냈으면 C 화면으로 넘어간다.
  const pendingReply = statusQuery.data?.pending_reply ?? null;
  const connected = statusQuery.data?.connected ?? false;
  const previousPendingRef = useRef<PendingReply | null>(null);
  useEffect(() => {
    const previous = previousPendingRef.current;
    previousPendingRef.current = pendingReply;
    if (previous && !pendingReply) {
      // 화면에서 골랐으면 이미 C 화면이 떠 있으니 그대로 둔다.
      setSentReply((current) => current ?? makeSentReply(previous.reply, !connected, null));
    }
  }, [pendingReply, connected, makeSentReply]);

  const press = (mailboxPress: MailboxPress, onDone?: (result: PressResult) => void) => {
    setPressFailed(false);
    pressMutation.mutate(mailboxPress, {
      onSuccess: (result) => {
        if (result !== 'ignored') onDone?.(result);
      },
      onError: () => setPressFailed(true),
    });
  };

  const chooseReplySender = (reply: QuickReply, resident: LocalResident | null) => {
    setPressFailed(false);
    pressMutation.mutate(
      { kind: 'reply-sender', residentId: resident?.id ?? null },
      {
        onSuccess: (result) => setSentReply(makeSentReply(reply, result === 'queued', resident?.name ?? null)),
        onError: (error) => {
          // 409: 고르기 전에 10초가 지나 이미 보냈다. 답장은 갔으니 C 화면을 보여준다.
          if (isAxiosError(error) && error.response?.status === 409) {
            setSentReply(makeSentReply(reply, !connected, null));
            return;
          }
          setPressFailed(true);
        },
      },
    );
  };

  if (statusQuery.isPending) {
    return <CenterMessage title="우체통을 켜고 있어요" />;
  }
  if (statusQuery.isError) {
    // 에이전트가 꺼져 있거나 다시 켜지는 중이다. 2초마다 다시 묻다가 붙으면 바로 화면이 바뀐다.
    return <CenterMessage title="우체통을 준비하고 있어요" description="잠시만 기다려 주세요" />;
  }

  const status = statusQuery.data;
  const isPressing = pressMutation.isPending;

  const residents = status.residents ?? [];

  let screen: ReactNode;
  // 아케이드 버튼은 C 화면이 떠 있어도 눌릴 수 있어서 E를 가장 먼저 본다.
  if (pendingReply && residents.length >= 2) {
    screen = (
      <ChooseSenderScreen
        // 새 답장이 오면 남은 시간을 다시 센다
        key={`${pendingReply.reply}-${status.last_quick_reply?.pressed_at ?? ''}`}
        pendingReply={pendingReply}
        residents={residents}
        isPressing={isPressing}
        onChoose={(resident) => chooseReplySender(pendingReply.reply, resident)}
      />
    );
  } else if (sentReply) {
    screen = <ReplySentScreen sentReply={sentReply} onDone={closeSentReply} />;
  } else if (status.print_failed && status.print_error_code === 'render_failed') {
    screen = (
      <PrepareFailedScreen
        gaveUp={status.gave_up_letter_count > 0}
        isPressing={isPressing}
        onRetry={() => press({ kind: 'paper-loaded' })}
      />
    );
  } else if (status.print_failed) {
    screen = (
      <PaperOutScreen
        errorCode={status.print_error_code}
        waitingCount={Math.max(status.waiting_letter_count, 1)}
        isPressing={isPressing}
        onPaperLoaded={() => press({ kind: 'paper-loaded' })}
      />
    );
  } else if (status.unread_letters.length > 0) {
    const latest = status.unread_letters[status.unread_letters.length - 1];
    screen = (
      <LetterArrivedScreen
        letters={status.unread_letters}
        // 프린터가 없으면(file) 인쇄될 종이 편지를 화면에 그대로 보여준다
        paperImageUrl={status.printer_mode === 'file' ? letterImageUrl(localApiUrl, latest.id) : null}
        ownerName={ownerOfMailbox(mailboxName)}
        isPressing={isPressing}
        onRead={() => press({ kind: 'read' })}
        onReply={(reply) =>
          press({ kind: 'quick-reply', reply }, (result) => {
            // choosing이면 다음 상태에서 E 화면(누가 보내세요?)이 뜬다.
            if (result === 'no_letter') {
              setNoLetterNotice(true);
              return;
            }
            if (result !== 'choosing') setSentReply(makeSentReply(reply, result === 'queued', null));
          })
        }
      />
    );
  } else if ((status.pickup_waiting_count ?? 0) > 0 || status.pickup_user_name) {
    const pickupUrl = status.pickup_url ?? null;
    screen = (
      <PickupScreen
        waitingCount={status.pickup_waiting_count ?? 0}
        qrImageUrl={pickupUrl ? pickupQrUrl(localApiUrl, pickupUrl) : null}
        expiresAt={status.pickup_expires_at ?? null}
        userName={status.pickup_user_name ?? null}
        isRequesting={pickupMutation.isPending}
        requestFailed={pickupMutation.isError || pickupMutation.data === false}
        onStart={() => pickupMutation.mutate()}
      />
    );
  } else {
    screen = (
      <IdleScreen
        lastQuickReply={status.last_quick_reply}
        joinQrImageUrl={status.join_qr ? joinQrUrl(localApiUrl) : null}
      />
    );
  }

  return (
    <div className="relative flex h-dvh w-full touch-manipulation flex-col overflow-hidden bg-cream px-8 pt-7 pb-8 text-cocoa select-none">
      {/* A(평소)는 가운데 큰 시계가 있어서 위쪽 시계를 숨긴다 */}
      <TopBar connected={status.connected} showClock={sentReply !== null || pendingReply !== null || !isIdle(status)} />
      {screen}
      {noLetterNotice && (
        <p role="status" className="mt-4 rounded-card bg-paper px-5 py-3 text-center text-3xl font-bold text-cocoa">
          아직 온 편지가 없어요
        </p>
      )}
      {pressFailed && (
        <p role="alert" className="mt-4 rounded-card bg-paper px-5 py-3 text-center text-2xl font-bold text-postbox-red">
          다시 한 번 눌러 주세요
        </p>
      )}
    </div>
  );
}

const NO_LETTER_NOTICE_MS = 3_000;

function isIdle(status: LocalStatus): boolean {
  return (
    !status.print_failed &&
    status.unread_letters.length === 0 &&
    !(status.pickup_waiting_count ?? 0) &&
    !status.pickup_user_name
  );
}

// ---- 위 막대: 시계와 연결 상태 ----

function TopBar({ connected, showClock }: { connected: boolean; showClock: boolean }) {
  const now = useNow();
  const { search } = useLocation();
  return (
    <header className="flex h-12 shrink-0 items-center justify-between">
      <span className="text-[28px] font-extrabold">{showClock ? clockFormat.format(now) : ''}</span>
      {/* 누르면 스피커 소리 테스트 화면으로 간다 (키오스크에는 주소창이 없어서) */}
      <Link
        to={{ pathname: 'sound-test', search }}
        className="inline-flex items-center gap-2 rounded-full bg-paper px-4 py-2 text-xl font-bold"
      >
        <span aria-hidden className={`size-3 rounded-full ${connected ? 'bg-sage' : 'bg-kraft'}`} />
        {connected ? '연결됨' : '연결 끊김'}
      </Link>
    </header>
  );
}

// ---- A 평소 ----

interface IdleScreenProps {
  lastQuickReply: LastQuickReply | null;
  /** 가족이 폰으로 찍어 이 우체통에 등록하는 QR. null이면 안 보여준다 */
  joinQrImageUrl: string | null;
}

function IdleScreen({ lastQuickReply, joinQrImageUrl }: IdleScreenProps) {
  const now = useNow();
  const [qrFailed, setQrFailed] = useState(false);
  return (
    <section className="flex min-h-0 flex-1 flex-col">
      <div className="flex flex-1 flex-col items-center justify-center gap-2 text-center">
        <p className="text-[32px] font-bold text-cocoa-soft">{dateWithWeekdayFormat.format(now)}</p>
        <p className="text-[104px] leading-tight font-extrabold tracking-tight">{clockFormat.format(now)}</p>
      </div>

      <div className="flex flex-col items-center gap-3 rounded-3xl bg-paper px-6 py-10 text-center shadow-[0_2px_12px_rgba(74,50,40,0.06)]">
        <span className="flex size-20 items-center justify-center rounded-2xl bg-pink-soft">
          <MailboxIcon size={56} />
        </span>
        <p className="mt-2 text-[36px] font-extrabold">새 편지가 없어요</p>
        <p className="text-[26px] text-cocoa-soft">편지가 오면 종이로 나와요</p>
      </div>

      {/* 가로 화면(600px 높이)에는 들어갈 자리가 없어서 세로 화면에서만 보여준다 */}
      {joinQrImageUrl && !qrFailed && (
        <div className="mt-4 flex flex-col items-center rounded-3xl bg-paper px-6 pt-5 pb-6 text-center shadow-[0_2px_12px_rgba(74,50,40,0.06)] [@media(max-height:800px)]:hidden">
          <p className="font-display text-[30px] leading-none">가족 연결</p>
          <div className="mt-4 rounded-2xl border-[3px] border-letter-pink bg-white p-3">
            {/* QR이 여백까지 45칸이라 180px이면 한 칸이 딱 4px이 되어 또렷하다 */}
            <img
              src={joinQrImageUrl}
              alt="가족 연결 QR"
              onError={() => setQrFailed(true)}
              className="block size-[180px] [image-rendering:pixelated]"
            />
          </div>
          <p className="mt-4 text-[22px] leading-snug break-keep text-cocoa-soft">
            휴대폰 카메라로 찍으면 편지를 보낼 수 있어요
          </p>
        </div>
      )}

      <p className="mt-6 h-8 text-center text-[22px] text-cocoa-soft">
        {lastQuickReply &&
          `지난 답장: ${QUICK_REPLY_LABELS[lastQuickReply.reply]} · ${relativeDay(new Date(lastQuickReply.pressed_at), now)}`}
      </p>
    </section>
  );
}

// ---- B 편지 왔어요 ----

interface LetterArrivedScreenProps {
  letters: UnreadLetter[];
  /** 프린터 대신 보여줄 종이 편지 이미지. null이면 글자로 보여준다 */
  paperImageUrl: string | null;
  ownerName: string;
  isPressing: boolean;
  onRead: () => void;
  onReply: (reply: QuickReply) => void;
}

function LetterArrivedScreen({ letters, paperImageUrl, ownerName, isPressing, onRead, onReply }: LetterArrivedScreenProps) {
  // 가장 최근 편지를 보여준다. 종이는 아직 인쇄 중일 수 있다.
  const latest = letters[letters.length - 1];
  const isQuick = latest.type === 'quick';
  const [paperFailedUrl, setPaperFailedUrl] = useState<string | null>(null);
  const showPaper = paperImageUrl !== null && paperFailedUrl !== paperImageUrl;

  return (
    <section className="flex min-h-0 flex-1 flex-col pt-5">
      <article className="flex min-h-0 flex-1 flex-col rounded-3xl border-[3px] border-letter-pink bg-paper px-7 py-6">
        <p className="flex items-center gap-3 text-[22px] text-cocoa-soft">
          <span className="rounded-full bg-postbox-red px-4 py-1 text-xl font-bold text-paper">새 편지</span>
          {ownerName}께 {letters.length}통
        </p>
        <h2 className="mt-3 text-[48px] leading-tight font-extrabold">{ownerName}께</h2>
        {latest.sender_name && (
          <p className="mt-1 text-[28px] font-bold text-postbox-red">
            {isQuick ? `${latest.sender_name}에서 보냈어요` : `${withSubject(latest.sender_name)} 보냈어요`}
          </p>
        )}
        {showPaper ? (
          <div className="mt-5 min-h-0 flex-1 overflow-y-auto">
            <img
              src={paperImageUrl}
              alt={latest.content}
              onError={() => setPaperFailedUrl(paperImageUrl)}
              className="mx-auto w-full max-w-[480px] border-2 border-dashed border-cocoa-soft bg-white [image-rendering:pixelated]"
            />
          </div>
        ) : (
          <p
            className={`mt-5 min-h-0 flex-1 overflow-y-auto break-keep whitespace-pre-wrap ${
              isQuick ? 'flex items-center justify-center font-display text-[72px]' : 'text-[36px] leading-[1.45] font-extrabold'
            }`}
          >
            {latest.content}
          </p>
        )}
        {latest.created_at && (
          <p className="mt-3 text-[22px] text-cocoa-soft">{relativeDateTime(new Date(latest.created_at))}</p>
        )}
      </article>

      <button
        type="button"
        disabled={isPressing}
        onClick={onRead}
        className="mt-5 h-24 shrink-0 rounded-3xl bg-sage text-[36px] font-extrabold transition-transform active:translate-y-1 disabled:opacity-60"
      >
        다 읽었어요
      </button>

      <p className="mt-6 text-[26px] font-bold">답장 보내기</p>
      <div className="mt-3 grid shrink-0 grid-cols-3 gap-3">
        {QUICK_REPLIES.map((quickReply) => (
          <button
            key={quickReply.reply}
            type="button"
            disabled={isPressing}
            onClick={() => onReply(quickReply.reply)}
            className={`h-28 rounded-3xl text-[30px] font-extrabold transition-transform active:translate-y-1 disabled:opacity-60 ${quickReply.buttonClassName}`}
          >
            {quickReply.label}
          </button>
        ))}
      </div>
    </section>
  );
}

// ---- C 답장 보냈어요 ----

const REPLY_SENT_SHOW_MS = 10_000;

interface SentReply {
  reply: QuickReply;
  /** 답장을 받는 사람 (웹으로 편지를 보낸 사람). 모르면 null */
  to: string | null;
  pairName: string;
  /** 인터넷이 끊겨 에이전트가 모아 둔 경우 */
  queued: boolean;
  /** "누가 보내세요?"에서 고른 어르신. 안 골랐으면 null */
  fromName: string | null;
}

function ReplySentScreen({ sentReply, onDone }: { sentReply: SentReply; onDone: () => void }) {
  useEffect(() => {
    const timer = setTimeout(onDone, REPLY_SENT_SHOW_MS);
    return () => clearTimeout(timer);
  }, [onDone]);

  const quickReply = QUICK_REPLIES.find((item) => item.reply === sentReply.reply) ?? QUICK_REPLIES[0];
  const to = sentReply.to ? `${callName(sentReply.to)}에게` : '가족에게';

  return (
    <section role="status" className="flex min-h-0 flex-1 flex-col">
      <div className="flex flex-1 flex-col items-center justify-center gap-8 text-center">
        <p
          className={`flex items-center gap-4 rounded-3xl border-[3px] px-14 py-10 text-[72px] font-extrabold ${quickReply.cardClassName}`}
        >
          <Heart size={64} fill="currentColor" aria-hidden />
          {quickReply.label}
        </p>
        <h2 className="text-[44px] leading-[1.35] font-extrabold">
          {sentReply.fromName && `${withSubject(sentReply.fromName)} `}
          {to}
          <br />
          {sentReply.queued ? '답장을 맡겨 뒀어요' : '답장을 보냈어요'}
        </h2>
        <p className="text-[28px] leading-[1.5] text-cocoa-soft">
          {sentReply.queued ? (
            <>
              인터넷이 연결되면
              <br />
              바로 보내요
            </>
          ) : (
            <>
              {sentReply.pairName}에서
              <br />
              바로 인쇄돼요
            </>
          )}
        </p>
      </div>

      <button
        type="button"
        onClick={onDone}
        className="h-24 shrink-0 rounded-3xl border-2 border-kraft bg-paper text-[34px] font-extrabold transition-transform active:translate-y-1"
      >
        처음으로
      </button>
      <p className="mt-4 text-center text-[22px] text-cocoa-soft">10초 뒤 자동으로 돌아가요</p>
    </section>
  );
}

// ---- E 누가 보내세요? ----

interface ChooseSenderScreenProps {
  pendingReply: PendingReply;
  residents: LocalResident[];
  isPressing: boolean;
  /** null이면 "다 같이" (우체통 이름으로 보낸다) */
  onChoose: (resident: LocalResident | null) => void;
}

function ChooseSenderScreen({ pendingReply, residents, isPressing, onChoose }: ChooseSenderScreenProps) {
  // 상태는 2초마다 오니 남은 시간은 화면에서 1초씩 센다.
  const [deadline] = useState(() => Date.now() + pendingReply.seconds_left * 1_000);
  const now = useNow(1_000);
  const secondsLeft = Math.max(0, Math.ceil((deadline - now.getTime()) / 1_000));
  const quickReply = QUICK_REPLIES.find((item) => item.reply === pendingReply.reply) ?? QUICK_REPLIES[0];

  return (
    <section className="flex min-h-0 flex-1 flex-col pt-5">
      <div className="flex flex-col items-center gap-5 text-center">
        <p
          className={`flex items-center gap-3 rounded-3xl border-[3px] px-10 py-4 text-[44px] font-extrabold ${quickReply.cardClassName}`}
        >
          <Heart size={40} fill="currentColor" aria-hidden />
          {quickReply.label}
        </p>
        <h2 className="text-[52px] leading-tight font-extrabold">누가 보내세요?</h2>
      </div>

      <div className="mt-8 flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto">
        {residents.map((resident) => (
          <button
            key={resident.id}
            type="button"
            disabled={isPressing}
            onClick={() => onChoose(resident)}
            className="min-h-28 shrink-0 rounded-3xl border-[3px] border-letter-pink bg-paper px-6 text-[48px] font-extrabold break-keep transition-transform active:translate-y-1 disabled:opacity-60"
          >
            {resident.name}
          </button>
        ))}
        <button
          type="button"
          disabled={isPressing}
          onClick={() => onChoose(null)}
          className="h-24 shrink-0 rounded-3xl border-2 border-kraft bg-paper text-[36px] font-extrabold transition-transform active:translate-y-1 disabled:opacity-60"
        >
          다 같이
        </button>
      </div>

      <p className="mt-5 text-center text-[24px] text-cocoa-soft">
        {secondsLeft > 0 ? `${secondsLeft}초 뒤에 그대로 보내요` : '보내는 중이에요'}
      </p>
    </section>
  );
}

// ---- 편지 받기 (공공장소 우체통) ----

interface PickupScreenProps {
  waitingCount: number;
  /** 받기 QR 이미지. null이면 [편지 받기] 버튼을 보여준다 */
  qrImageUrl: string | null;
  expiresAt: string | null;
  /** 확인된 사람 이름. 있으면 "○○님 편지를 인쇄해요" */
  userName: string | null;
  isRequesting: boolean;
  /** 서버에 연결이 없거나 요청이 실패했다 */
  requestFailed: boolean;
  onStart: () => void;
}

function PickupScreen({ waitingCount, qrImageUrl, expiresAt, userName, isRequesting, requestFailed, onStart }: PickupScreenProps) {
  const now = useNow(1_000);

  if (userName) {
    return (
      <section role="status" className="flex min-h-0 flex-1 flex-col items-center justify-center gap-6 text-center">
        <span className="flex size-32 items-center justify-center rounded-full bg-paper text-sage">
          <ScrollText size={72} aria-hidden />
        </span>
        <h2 className="text-[48px] leading-tight font-extrabold break-keep">{userName}님 편지를 인쇄해요</h2>
        <p className="text-[28px] text-cocoa-soft">종이가 나오면 꺼내 주세요</p>
      </section>
    );
  }

  const secondsLeft = expiresAt ? Math.max(0, Math.ceil((new Date(expiresAt).getTime() - now.getTime()) / 1_000)) : 0;

  return (
    <section className="flex min-h-0 flex-1 flex-col">
      <div className="flex flex-1 flex-col items-center justify-center gap-6 text-center">
        <span className="flex size-28 items-center justify-center rounded-2xl bg-pink-soft">
          <MailboxIcon size={64} />
        </span>
        <h2 className="text-[48px] leading-tight font-extrabold">편지 {waitingCount}통이 기다려요</h2>

        {qrImageUrl && secondsLeft > 0 ? (
          <div className="flex flex-col items-center">
            <div className="rounded-2xl border-[3px] border-letter-pink bg-white p-3">
              <img src={qrImageUrl} alt="편지 받기 QR" className="block size-[240px] [image-rendering:pixelated]" />
            </div>
            <p className="mt-5 text-[28px] leading-snug break-keep">휴대폰 카메라로 찍어 주세요</p>
            <p className="mt-2 text-[24px] text-cocoa-soft">
              {Math.floor(secondsLeft / 60)}분 {String(secondsLeft % 60).padStart(2, '0')}초 남았어요
            </p>
          </div>
        ) : (
          <p className="text-[28px] leading-[1.5] break-keep text-cocoa-soft">
            우체통에 등록한 휴대폰으로
            <br />
            확인하면 인쇄돼요
          </p>
        )}
      </div>

      {requestFailed && (
        <p role="alert" className="mb-4 text-center text-[26px] font-bold text-postbox-red">
          인터넷이 연결되면 다시 눌러 주세요
        </p>
      )}
      {!(qrImageUrl && secondsLeft > 0) && (
        <button
          type="button"
          disabled={isRequesting}
          onClick={onStart}
          className="h-28 shrink-0 rounded-3xl bg-postbox-red text-[40px] font-extrabold text-paper transition-transform active:translate-y-1 disabled:opacity-60"
        >
          편지 받기
        </button>
      )}
    </section>
  );
}

// ---- D 종이가 다 떨어졌어요 ----

interface PaperOutScreenProps {
  /** paper_out이면 "종이가 다 떨어졌어요", printer_offline이면 연결 안내, 그 밖은 일반 인쇄 실패 */
  errorCode: string | null;
  waitingCount: number;
  isPressing: boolean;
  onPaperLoaded: () => void;
}

// 롤지는 남아 있는데 프린터(맥)에 연결이 안 될 때 "종이가 다 떨어졌어요"가 뜨면 헷갈린다.
// 에이전트가 프린터가 다시 준비되면 알아서 다시 인쇄하므로, 종이 문제가 아니면 기다리면 된다고 알려 준다.
const PRINT_PROBLEM_TEXT: Record<string, { title: string; body: [string, string]; hint: string; button: string }> = {
  paper_out: {
    title: '종이가 다 떨어졌어요',
    body: ['새 종이를 넣고', '아래 버튼을 눌러 주세요'],
    hint: '종이를 넣으면 바로 나와요',
    button: '종이 넣었어요',
  },
  printer_offline: {
    title: '프린터와 연결이 안 돼요',
    body: ['프린터가 다시 연결되면', '저절로 나와요'],
    hint: '기다리시면 돼요',
    button: '다시 해 보기',
  },
  other: {
    title: '인쇄가 안 됐어요',
    body: ['잠시 뒤 다시 해 볼게요', '급하면 아래 버튼을 눌러 주세요'],
    hint: '프린터가 준비되면 나와요',
    button: '다시 해 보기',
  },
};

function PaperOutScreen({ errorCode, waitingCount, isPressing, onPaperLoaded }: PaperOutScreenProps) {
  const text = PRINT_PROBLEM_TEXT[errorCode ?? 'other'] ?? PRINT_PROBLEM_TEXT.other;
  return (
    <section role="alert" className="flex min-h-0 flex-1 flex-col">
      <div className="flex flex-1 flex-col items-center justify-center gap-6 text-center">
        <span className="flex size-32 items-center justify-center rounded-full bg-paper text-postbox-red">
          <ScrollText size={72} aria-hidden />
        </span>
        <h2 className="text-[44px] leading-tight font-extrabold">{text.title}</h2>
        <p className="text-[30px] leading-[1.5]">
          {text.body[0]}
          <br />
          {text.body[1]}
        </p>
        <div className="mt-4 w-full rounded-3xl border-2 border-thanks bg-thanks/25 px-6 py-6">
          <p className="text-[30px] font-extrabold">편지 {waitingCount}통이 기다리고 있어요</p>
          <p className="mt-1 text-[24px] text-cocoa-soft">{text.hint}</p>
        </div>
      </div>

      <button
        type="button"
        disabled={isPressing}
        onClick={onPaperLoaded}
        className="h-28 shrink-0 rounded-3xl bg-postbox-red text-[38px] font-extrabold text-paper transition-transform active:translate-y-1 disabled:opacity-60"
      >
        {text.button}
      </button>
    </section>
  );
}

// ---- 편지를 준비하지 못했어요 (피그마에 없음, D 모양을 따른다) ----

interface PrepareFailedScreenProps {
  /** 3번 다 실패해서 멈췄으면 true. 아니면 에이전트가 알아서 다시 해 보는 중이다 */
  gaveUp: boolean;
  isPressing: boolean;
  onRetry: () => void;
}

function PrepareFailedScreen({ gaveUp, isPressing, onRetry }: PrepareFailedScreenProps) {
  return (
    <section role="alert" className="flex min-h-0 flex-1 flex-col">
      <div className="flex flex-1 flex-col items-center justify-center gap-6 text-center">
        <span className="flex size-32 items-center justify-center rounded-full bg-paper text-postbox-red">
          <MailWarning size={72} aria-hidden />
        </span>
        <h2 className="text-[44px] leading-tight font-extrabold">
          편지를 준비하지
          <br />
          못했어요
        </h2>
        {gaveUp ? (
          <p className="text-[30px] leading-[1.5]">
            아래 버튼을 누르면
            <br />
            다시 해 볼게요
          </p>
        ) : (
          <p className="flex items-center gap-3 text-[30px] leading-[1.5]">
            <Loader2 size={32} className="animate-spin text-letter-pink" aria-hidden />
            다시 해 보고 있어요
          </p>
        )}
        <p className="mt-4 w-full rounded-3xl bg-paper px-6 py-5 text-[24px] text-cocoa-soft">
          계속 안 되면 가족에게 알려 주세요
        </p>
      </div>

      {gaveUp && (
        <button
          type="button"
          disabled={isPressing}
          onClick={onRetry}
          className="h-28 shrink-0 rounded-3xl bg-postbox-red text-[38px] font-extrabold text-paper transition-transform active:translate-y-1 disabled:opacity-60"
        >
          다시 해 보기
        </button>
      )}
    </section>
  );
}

// ---- 공통 ----

const QUICK_REPLIES: { reply: QuickReply; label: string; buttonClassName: string; cardClassName: string }[] = [
  {
    reply: 'thanks',
    label: '고마워',
    buttonClassName: 'bg-thanks',
    cardClassName: 'border-thanks bg-thanks/40 text-cocoa',
  },
  {
    reply: 'love',
    label: '사랑해',
    buttonClassName: 'bg-love',
    cardClassName: 'border-letter-pink bg-pink-soft text-postbox-red',
  },
  {
    reply: 'miss',
    label: '보고싶어',
    buttonClassName: 'bg-miss',
    cardClassName: 'border-miss bg-miss/40 text-cocoa',
  },
];

const QUICK_REPLY_LABELS: Record<QuickReply, string> = {
  thanks: '고마워',
  love: '사랑해',
  miss: '보고싶어',
};

function useNow(refreshMs = 10_000): Date {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const timer = setInterval(() => setNow(new Date()), refreshMs);
    return () => clearInterval(timer);
  }, [refreshMs]);
  return now;
}

function CenterMessage({ title, description }: { title: string; description?: string }) {
  return (
    <div className="flex h-dvh w-full flex-col items-center justify-center gap-6 bg-cream px-10 text-center text-cocoa select-none">
      <Loader2 size={72} className="animate-spin text-letter-pink" aria-hidden />
      <h1 className="text-[44px] leading-tight font-extrabold">{title}</h1>
      {description && <p className="text-[28px] text-cocoa-soft">{description}</p>}
    </div>
  );
}
