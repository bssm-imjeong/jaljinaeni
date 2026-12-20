import { useEffect, useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { isAxiosError } from 'axios';
import { CircleCheck, CircleX, Loader2 } from 'lucide-react';

import { fetchSelfTestStatus, startSelfTest, type SelfTestStepName } from '../api/admin';

const DEVICES = [
  { id: 'mailbox-a', name: '우체통 A' },
  { id: 'mailbox-b', name: '우체통 B' },
];
const POLL_MS = 1_000;
// 이만큼 기다려도 첫 응답이 없으면 우체통 프로그램이 테스트를 모르는 옛 버전이거나 멈춘 것이다
const NO_ANSWER_MS = 10_000;

const STEP_LABELS: Record<SelfTestStepName, string> = {
  screen: '화면',
  printer: '프린터',
  sound: '소리',
  flag: '깃발',
  led: 'LED',
  buzzer: '부저',
  buttons: '답장 버튼',
};

const FAILURE_LABELS: Record<string, string> = {
  screen_closed: '우체통 화면이 안 떠 있어요',
  printer_offline: '프린터(맥)에 연결이 안 돼요',
  paper_out: '종이가 없어요',
  print_failed: '인쇄하지 못했어요',
  render_failed: '편지 그림을 못 만들었어요',
  sound_failed: '소리가 나오지 않았어요',
  not_connected: '부품을 찾지 못했어요',
};

/** 전원을 켠 뒤 우체통이 바로 되는지 한 번에 시험한다. 테스트 종이가 한 장 나온다. */
export function SelfTestPanel({ token }: { token: string }) {
  return (
    <section className="flex flex-col gap-3 rounded-card border-2 border-kraft bg-paper px-4 py-3">
      <div>
        <h2 className="text-lg font-bold">우체통 테스트</h2>
        <p className="text-sm text-cocoa-soft">
          누르면 편지가 온 것처럼 움직이고 테스트 종이가 한 장 나와요. 깃발, LED, 부저, 소리는 직접 보고 들어 주세요.
        </p>
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        {DEVICES.map((device) => (
          <DeviceSelfTest key={device.id} token={token} deviceId={device.id} name={device.name} />
        ))}
      </div>
    </section>
  );
}

function DeviceSelfTest({ token, deviceId, name }: { token: string; deviceId: string; name: string }) {
  const [testId, setTestId] = useState<string | null>(null);
  const [isLate, setIsLate] = useState(false);
  const startMutation = useMutation({
    mutationFn: () => startSelfTest(token, deviceId),
    onMutate: () => {
      setTestId(null);
      setIsLate(false);
    },
    onSuccess: setTestId,
  });
  const statusQuery = useQuery({
    queryKey: ['admin', 'self-test', deviceId, testId, token],
    queryFn: () => fetchSelfTestStatus(token, deviceId),
    enabled: testId !== null,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status?.test_id === testId && !status?.running ? false : POLL_MS;
    },
  });

  const status = testId !== null && statusQuery.data?.status?.test_id === testId ? statusQuery.data.status : null;
  const hasAnswer = status !== null;
  useEffect(() => {
    if (testId === null || hasAnswer) return;
    const timer = setTimeout(() => setIsLate(true), NO_ANSWER_MS);
    return () => clearTimeout(timer);
  }, [testId, hasAnswer]);

  const isDisconnected = testId !== null && statusQuery.data?.connected === false && (status === null || status.running);
  const hasNoAnswer = isLate && !hasAnswer;
  const isRunning =
    startMutation.isPending || (testId !== null && !isDisconnected && !hasNoAnswer && (status === null || status.running));
  const failedCount = status?.steps.filter((step) => step.state === 'failed').length ?? 0;

  let problem: string | null = null;
  if (startMutation.isError) {
    const detail = isAxiosError(startMutation.error) ? startMutation.error.response?.data?.detail : undefined;
    problem = typeof detail === 'string' ? detail : '테스트를 시작하지 못했어요. 다시 눌러 주세요.';
  } else if (isDisconnected) problem = '테스트하는 동안 우체통 연결이 끊겼어요.';
  else if (hasNoAnswer) problem = '우체통이 대답하지 않아요. 우체통 프로그램을 새로 받아야 할 수 있어요.';
  else if (statusQuery.isError) problem = '테스트 결과를 불러오지 못했어요.';

  return (
    <div className="flex flex-col gap-2 rounded-field border-2 border-kraft bg-cream p-3">
      <div className="flex items-center justify-between gap-2">
        <h3 className="font-bold">{name}</h3>
        <button
          type="button"
          aria-label={`${name} 테스트`}
          disabled={isRunning}
          onClick={() => startMutation.mutate()}
          className="min-h-12 min-w-28 rounded-field border-2 border-postbox-red bg-postbox-red px-4 font-bold text-paper disabled:opacity-50"
        >
          {isRunning ? '테스트 중' : '테스트'}
        </button>
      </div>
      {problem && (
        <p role="alert" className="text-sm font-bold text-postbox-red">
          {problem}
        </p>
      )}
      {status && (
        <ul className="flex flex-col gap-1 text-sm">
          {status.steps.map((step) => (
            <li key={step.name} className="flex items-center gap-2">
              {step.state === 'ok' && <CircleCheck size={18} className="shrink-0 text-sage" aria-label="됨" />}
              {step.state === 'failed' && <CircleX size={18} className="shrink-0 text-postbox-red" aria-label="안 됨" />}
              {step.state === 'running' && (
                <Loader2 size={18} className="shrink-0 animate-spin" aria-label="확인 중" />
              )}
              <span className="font-bold">{STEP_LABELS[step.name] ?? step.name}</span>
              {step.state === 'failed' && <span>{FAILURE_LABELS[step.detail ?? ''] ?? step.detail}</span>}
            </li>
          ))}
        </ul>
      )}
      {status && !status.running && (
        <p role="status" className={`font-bold ${failedCount > 0 ? 'text-postbox-red' : ''}`}>
          {failedCount > 0 ? `${failedCount}가지가 안 돼요` : '모두 잘 돼요'}
        </p>
      )}
    </div>
  );
}
