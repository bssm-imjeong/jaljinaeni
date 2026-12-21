import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { KeyRound, Loader2, LogOut, Printer, RefreshCw, Users } from 'lucide-react';
import { Link } from 'react-router-dom';

import {
  fetchDeviceErrors,
  fetchLetterStats,
  fetchPrinterProblems,
  type DeviceError,
  type PrinterProblem,
} from '../api/admin';
import { getErrorStatus } from '../api/client';
import { AdminGate } from '../components/AdminGate';
import { AdminTokenChangeForm } from '../components/AdminTokenChangeForm';
import { DemoModeSwitch } from '../components/DemoModeSwitch';
import { SelfTestPanel } from '../components/SelfTestPanel';

const REFRESH_MS = 30_000;

const ERROR_CODE_LABELS: Record<string, string> = {
  render_failed: '편지 이미지를 못 만듦',
  paper_out: '용지 없음',
  printer_offline: '프린터 연결 안 됨',
  print_failed: '인쇄 실패',
  printer_unreachable: '프린터(맥) 연결 끊김',
};

/** /admin 관리자 페이지: 우체통 오류 목록. 관리자 구글 계정(ADMIN_EMAILS)이나 비상용 관리자 토큰이 있어야 본다. */
export function AdminPage() {
  return (
    <AdminGate title="잘지내니 관리자">
      {(auth) => <ErrorList token={auth.token} onTokenChanged={auth.setToken} onLogout={auth.logout} />}
    </AdminGate>
  );
}

interface ErrorListProps {
  token: string;
  onTokenChanged: (newToken: string) => void;
  onLogout: () => void;
}

function ErrorList({ token, onTokenChanged, onLogout }: ErrorListProps) {
  const [isChangingToken, setIsChangingToken] = useState(false);
  const [tokenChanged, setTokenChanged] = useState(false);
  const errorsQuery = useQuery({
    queryKey: ['admin', 'device-errors', token],
    queryFn: () => fetchDeviceErrors(token),
    refetchInterval: REFRESH_MS,
    retry: (failureCount, error) => getErrorStatus(error) !== 401 && failureCount < 2,
  });

  const printerProblemsQuery = useQuery({
    queryKey: ['admin', 'printer-problems', token],
    queryFn: () => fetchPrinterProblems(token),
    refetchInterval: REFRESH_MS,
    retry: (failureCount, error) => getErrorStatus(error) !== 401 && failureCount < 2,
  });

  const letterStatsQuery = useQuery({
    queryKey: ['admin', 'letter-stats', token],
    queryFn: () => fetchLetterStats(token),
    refetchInterval: REFRESH_MS,
    retry: (failureCount, error) => getErrorStatus(error) !== 401 && failureCount < 2,
  });

  const status = errorsQuery.isError ? getErrorStatus(errorsQuery.error) : undefined;

  return (
    <main className="mx-auto flex min-h-dvh max-w-5xl flex-col gap-5 px-5 py-8">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-display text-3xl">우체통 오류</h1>
          <p className="text-sm text-cocoa-soft">우체통이 3번 다시 해도 안 돼서 멈춘 오류예요. 30초마다 새로 불러와요.</p>
        </div>
        <div className="flex gap-2">
          <Link
            to="/admin/printer"
            className="flex items-center gap-1 rounded-field border-2 border-kraft bg-paper px-3 py-2 font-bold"
          >
            <Printer size={18} aria-hidden />
            프린터 설정
          </Link>
          <button
            type="button"
            onClick={() => {
              errorsQuery.refetch();
              letterStatsQuery.refetch();
            }}
            className="flex items-center gap-1 rounded-field border-2 border-kraft bg-paper px-3 py-2 font-bold"
          >
            <RefreshCw size={18} aria-hidden className={errorsQuery.isFetching ? 'animate-spin' : ''} />
            새로고침
          </button>
          <button
            type="button"
            onClick={() => {
              setIsChangingToken((value) => !value);
              setTokenChanged(false);
            }}
            aria-expanded={isChangingToken}
            className="flex items-center gap-1 rounded-field border-2 border-kraft bg-paper px-3 py-2 font-bold"
          >
            <KeyRound size={18} aria-hidden />
            토큰 바꾸기
          </button>
          <button
            type="button"
            onClick={onLogout}
            className="flex items-center gap-1 rounded-field border-2 border-kraft bg-paper px-3 py-2 font-bold"
          >
            <LogOut size={18} aria-hidden />
            나가기
          </button>
        </div>
      </header>

      {isChangingToken && (
        <AdminTokenChangeForm
          currentToken={token}
          onChanged={(newToken) => {
            setIsChangingToken(false);
            setTokenChanged(true);
            onTokenChanged(newToken);
          }}
          onCancel={() => setIsChangingToken(false)}
        />
      )}
      {tokenChanged && <Notice tone="ok">관리자 토큰을 바꿨어요. 이제 새 토큰으로 들어와야 해요.</Notice>}

      {letterStatsQuery.data && (
        <section className="flex items-center gap-3 rounded-card border-2 border-kraft bg-paper px-4 py-3">
          <Users size={28} aria-hidden className="text-postbox-red" />
          <p>
            <span className="text-sm text-cocoa-soft">편지를 쓴 계정</span>
            <span className="block font-display text-3xl">{letterStatsQuery.data.writers}명</span>
          </p>
          <p className="ml-auto text-right text-sm text-cocoa-soft">
            보낸 편지 {letterStatsQuery.data.letters}통
            <span className="block">버튼 답장은 빼고 세요</span>
          </p>
        </section>
      )}

      <DemoModeSwitch token={token} />
      <SelfTestPanel token={token} />

      {printerProblemsQuery.data && printerProblemsQuery.data.length > 0 && (
        <PrinterProblems problems={printerProblemsQuery.data} />
      )}

      {errorsQuery.isPending && (
        <p className="flex items-center gap-2 text-cocoa-soft">
          <Loader2 size={20} className="animate-spin" aria-hidden />
          불러오는 중
        </p>
      )}
      {status === 401 && <Notice tone="error">관리자 권한이 없어요. 나가기를 누르고 다시 들어와 주세요.</Notice>}
      {status === 503 && <Notice tone="error">서버에 관리자 토큰이 설정되지 않았거나 토큰 파일을 읽지 못했어요.</Notice>}
      {errorsQuery.isError && status !== 401 && status !== 503 && (
        <Notice tone="error">오류 목록을 불러오지 못했어요. 잠시 뒤 다시 시도해 주세요.</Notice>
      )}
      {errorsQuery.isSuccess && errorsQuery.data.length === 0 && <Notice tone="ok">기록된 오류가 없어요.</Notice>}
      {errorsQuery.isSuccess && errorsQuery.data.length > 0 && <ErrorTable errors={errorsQuery.data} />}
    </main>
  );
}

function PrinterProblems({ problems }: { problems: PrinterProblem[] }) {
  return (
    <section role="alert" className="rounded-card border-2 border-postbox-red bg-paper px-4 py-3">
      <h2 className="font-bold text-postbox-red">프린터가 안 되는 우체통이 있어요</h2>
      <ul className="mt-2 flex flex-col gap-1 text-sm">
        {problems.map((problem) => (
          <li key={problem.device_id}>
            <span className="font-bold">{problem.device_id}</span> ·{' '}
            {problem.error ?? `맥 ${problem.host ?? '?'}에 연결 안 됨`} · {minutesSince(problem.since)}분째
          </li>
        ))}
      </ul>
      <p className="mt-2 text-sm">
        맥이 잠들었거나 IP가 바뀌었을 수 있어요.{' '}
        <Link to="/admin/printer" className="font-bold underline">
          프린터 설정
        </Link>
        에서 맥 주소를 확인해 주세요.
      </p>
    </section>
  );
}

function minutesSince(isoTime: string): number {
  return Math.max(0, Math.floor((Date.now() - new Date(isoTime).getTime()) / 60_000));
}

function ErrorTable({ errors }: { errors: DeviceError[] }) {
  return (
    <div className="overflow-x-auto rounded-card border-2 border-kraft bg-paper">
      <table className="w-full text-left text-sm">
        <thead className="bg-field">
          <tr>
            <th className="px-3 py-2">시각</th>
            <th className="px-3 py-2">우체통</th>
            <th className="px-3 py-2">오류</th>
            <th className="px-3 py-2">편지</th>
            <th className="px-3 py-2">시도</th>
            <th className="px-3 py-2">내용</th>
          </tr>
        </thead>
        <tbody>
          {errors.map((error) => (
            <tr key={error.id} className="border-t border-paper-line align-top">
              <td className="px-3 py-2 whitespace-nowrap">{adminTimeFormat.format(new Date(error.created_at))}</td>
              <td className="px-3 py-2 whitespace-nowrap">{error.device_id}</td>
              <td className="px-3 py-2">
                <span className="font-bold">{ERROR_CODE_LABELS[error.code] ?? error.code}</span>
                <span className="block text-xs text-cocoa-soft">{error.code}</span>
              </td>
              <td className="px-3 py-2">{error.letter_id ?? '-'}</td>
              <td className="px-3 py-2">{error.attempts ?? '-'}</td>
              <td className="px-3 py-2 font-mono text-xs break-all">{error.detail ?? '-'}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Notice({ tone, children }: { tone: 'ok' | 'error'; children: string }) {
  return (
    <p
      role={tone === 'error' ? 'alert' : 'status'}
      className={`rounded-card border-2 px-4 py-3 font-bold ${tone === 'error' ? 'border-postbox-red bg-paper text-postbox-red' : 'border-sage bg-paper'}`}
    >
      {children}
    </p>
  );
}

const adminTimeFormat = new Intl.DateTimeFormat('ko-KR', {
  timeZone: 'Asia/Seoul',
  month: 'numeric',
  day: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
  second: '2-digit',
});
