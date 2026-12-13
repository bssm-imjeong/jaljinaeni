import { useState, type FormEvent } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { isAxiosError } from 'axios';
import { Printer } from 'lucide-react';

import {
  fetchPrinterStatus,
  fetchReportedPrintHost,
  sendPrintLayoutCommand,
  sendPrinterCommand,
  type DevicePrinterStatus,
  type PrintLayout,
  type PrintPaper,
  type PrinterCommand,
} from '../api/admin';
import { Button } from '../components/Button';

// /admin과 같은 저장소 키라서 /admin에서 넣은 토큰을 그대로 쓴다.
const TOKEN_STORAGE_KEY = 'jaljinaeni.adminToken';
const DEVICE_IDS = ['mailbox-a', 'mailbox-b'] as const;
const DEFAULT_QUEUE = 'YXQ_HM_24_28_2';
// 서버(admin/schemas.py)와 같은 규칙
const HOST_PATTERN = /^[A-Za-z0-9.-]{1,253}$/;
const QUEUE_PATTERN = /^[A-Za-z0-9_.-]{1,127}$/;

type PrinterMode = PrinterCommand['mode'];

const PRINT_LAYOUT_OPTIONS: { value: PrintLayout; label: string; description: string }[] = [
  { value: 'a4', label: 'A4 꽉 차게', description: '글자를 한 장에 들어가는 가장 크게' },
  { value: 'receipt', label: '영수증 모양', description: '58mm 감열지 디자인 (A4에서는 13cm 폭)' },
];

const PAPER_OPTIONS: { value: PrintPaper; label: string; description: string }[] = [
  { value: 'roll', label: '롤지', description: '편지 길이만큼만 써요 (A4 폭)' },
  { value: 'a4', label: 'A4 낱장', description: '짧은 편지도 A4 한 장 길이' },
];

interface PrinterForm {
  mode: PrinterMode;
  host: string;
  queue: string;
}

/**
 * /admin/printer 맥 공유 프린터 주소 바꾸기 (관리자).
 * 학교에 가면 맥 IP가 바뀐다. 여기서 [적용]하면 서버 → WebSocket(printer_command) → 우체통이 CUPS 큐를 다시 등록한다.
 * 서버는 저장하지 않는다. 설정은 우체통 파이(device/data/printer.json)에 남는다.
 */
export function AdminPrinterPage() {
  const [token, setToken] = useState(() => readStoredToken());
  const [tokenInput, setTokenInput] = useState('');
  const [forms, setForms] = useState<Record<string, PrinterForm>>(() =>
    Object.fromEntries(DEVICE_IDS.map((deviceId) => [deviceId, { mode: 'cups', host: '', queue: DEFAULT_QUEUE }])),
  );
  const [messages, setMessages] = useState<Record<string, string>>({});
  const queryClient = useQueryClient();
  const reportedQuery = useQuery({
    queryKey: ['admin', 'print-host', token],
    queryFn: () => fetchReportedPrintHost(token),
    enabled: Boolean(token),
    refetchInterval: 10_000,
  });
  const reported = reportedQuery.data?.host ? reportedQuery.data : null;

  function handleToken(event: FormEvent) {
    event.preventDefault();
    if (!tokenInput.trim()) return;
    storeToken(tokenInput.trim());
    setToken(tokenInput.trim());
  }

  function updateForm(deviceId: string, change: Partial<PrinterForm>) {
    setForms((current) => ({ ...current, [deviceId]: { ...current[deviceId], ...change } }));
  }

  async function applyLayout(deviceId: string, layout: PrintLayout, paper?: PrintPaper) {
    try {
      await sendPrintLayoutCommand(token, deviceId, layout, paper);
      setMessages((current) => ({ ...current, [deviceId]: '인쇄 크기를 보냈어요. 다음 편지부터 바뀌어요' }));
      setTimeout(() => queryClient.invalidateQueries({ queryKey: ['admin', 'printer'] }), 1_000);
    } catch (error) {
      const detail = isAxiosError(error) ? error.response?.data?.detail : undefined;
      setMessages((current) => ({
        ...current,
        [deviceId]: typeof detail === 'string' ? detail : '인쇄 크기를 보내지 못했어요',
      }));
    }
  }

  async function apply(deviceId: string) {
    const form = forms[deviceId];
    const command: PrinterCommand =
      form.mode === 'file' ? { mode: 'file' } : { mode: 'cups', host: form.host.trim(), queue: form.queue.trim() };
    if (command.mode === 'cups' && (!HOST_PATTERN.test(command.host) || !QUEUE_PATTERN.test(command.queue))) {
      setMessages((current) => ({ ...current, [deviceId]: '맥 주소나 큐 이름 형식이 틀렸어요' }));
      return;
    }
    try {
      await sendPrinterCommand(token, deviceId, command);
      setMessages((current) => ({ ...current, [deviceId]: '보냈어요. 우체통이 적용하는 중…' }));
      setTimeout(() => queryClient.invalidateQueries({ queryKey: ['admin', 'printer'] }), 1_000);
    } catch (error) {
      const detail = isAxiosError(error) ? error.response?.data?.detail : undefined;
      setMessages((current) => ({
        ...current,
        [deviceId]: typeof detail === 'string' ? detail : '보내지 못했어요',
      }));
    }
  }

  if (!token) {
    return (
      <main className="mx-auto flex min-h-dvh max-w-md flex-col justify-center gap-4 px-5">
        <h1 className="font-display text-3xl">프린터 설정</h1>
        <form onSubmit={handleToken} className="flex flex-col gap-3">
          <label htmlFor="admin-token" className="font-bold">
            관리자 토큰
          </label>
          <input
            id="admin-token"
            type="password"
            autoComplete="off"
            value={tokenInput}
            onChange={(event) => setTokenInput(event.target.value)}
            className="min-h-12 rounded-field border-2 border-kraft bg-paper px-4 outline-none focus:border-letter-pink"
          />
          <Button type="submit">들어가기</Button>
        </form>
      </main>
    );
  }

  return (
    <main className="mx-auto flex min-h-dvh max-w-3xl flex-col gap-5 px-5 py-8">
      <header>
        <h1 className="flex items-center gap-2 font-display text-3xl">
          <Printer size={28} aria-hidden /> 프린터 설정
        </h1>
        <p className="mt-2 rounded-card bg-kraft/60 p-3 text-sm leading-[1.6]">
          맥 터미널에서 <code className="font-bold">ipconfig getifaddr en0</code> 으로 맥 주소를 확인해 넣어 주세요. 맥과
          우체통이 같은 와이파이에 있어야 해요.
        </p>
      </header>

      {reported ? (
        <section className="flex flex-wrap items-center justify-between gap-3 rounded-card border-2 border-sage bg-paper p-4">
          <p>
            맥이 알려 준 주소: <span className="font-bold">{reported.host}</span> / {reported.queue}
            <span className="block text-sm text-cocoa-soft">
              {reported.reported_at ? new Date(reported.reported_at).toLocaleTimeString('ko-KR') : ''} · 우체통이 다른
              주소를 쓰면 서버가 자동으로 맞춰요
            </span>
          </p>
          <button
            type="button"
            onClick={() =>
              DEVICE_IDS.forEach((deviceId) =>
                updateForm(deviceId, { mode: 'cups', host: reported.host ?? '', queue: reported.queue ?? DEFAULT_QUEUE }),
              )
            }
            className="rounded-field border-2 border-kraft bg-cream px-3 py-2 font-bold"
          >
            이 주소로 채우기
          </button>
        </section>
      ) : (
        <p className="text-sm text-cocoa-soft">
          맥 자동 알림이 아직 없어요. 맥에서 device/scripts/mac_print_host.sh install 을 하면 주소가 바뀔 때 자동으로 맞춰요.
        </p>
      )}

      <Button onClick={() => DEVICE_IDS.forEach((deviceId) => apply(deviceId))}>두 대 모두 적용</Button>

      {DEVICE_IDS.map((deviceId) => (
        <DevicePrinterRow
          key={deviceId}
          token={token}
          deviceId={deviceId}
          form={forms[deviceId]}
          message={messages[deviceId] ?? ''}
          onChange={(change) => updateForm(deviceId, change)}
          onApply={() => apply(deviceId)}
          onLayout={(layout, paper) => applyLayout(deviceId, layout, paper)}
        />
      ))}
    </main>
  );
}

interface DevicePrinterRowProps {
  token: string;
  deviceId: string;
  form: PrinterForm;
  message: string;
  onChange: (change: Partial<PrinterForm>) => void;
  onApply: () => void;
  onLayout: (layout: PrintLayout, paper?: PrintPaper) => void;
}

function DevicePrinterRow({ token, deviceId, form, message, onChange, onApply, onLayout }: DevicePrinterRowProps) {
  const statusQuery = useQuery({
    queryKey: ['admin', 'printer', token, deviceId],
    queryFn: () => fetchPrinterStatus(token, deviceId),
    refetchInterval: 2_000,
  });
  const connected = statusQuery.data?.connected ?? false;
  const printer = statusQuery.data?.status ?? null;
  const unauthorized = isAxiosError(statusQuery.error) && statusQuery.error.response?.status === 401;

  return (
    <section className="flex flex-col gap-3 rounded-card border-2 border-kraft bg-paper p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-xl font-extrabold">{deviceId}</h2>
        <span className={connected ? 'font-bold' : 'font-bold text-postbox-red'}>
          {unauthorized ? '관리자 토큰이 맞지 않아요' : connected ? '● 서버에 연결됨' : '○ 서버에 연결 안 됨'}
        </span>
      </div>

      <div className="grid gap-3 sm:grid-cols-[auto_1fr_1fr_auto] sm:items-end">
        <label className="flex flex-col gap-1 text-sm font-bold">
          방식
          <select
            value={form.mode}
            onChange={(event) => onChange({ mode: event.target.value as PrinterMode })}
            className="min-h-12 rounded-field border-2 border-kraft bg-cream px-3 font-normal"
          >
            <option value="cups">감열 A4 (맥 공유)</option>
            <option value="file">프린터 없이 (file)</option>
          </select>
        </label>
        <label className="flex flex-col gap-1 text-sm font-bold">
          맥 주소
          <input
            value={form.host}
            disabled={form.mode === 'file'}
            onChange={(event) => onChange({ host: event.target.value })}
            placeholder="192.168.0.12"
            inputMode="decimal"
            className="min-h-12 rounded-field border-2 border-kraft bg-cream px-3 font-normal disabled:opacity-50"
          />
        </label>
        <label className="flex flex-col gap-1 text-sm font-bold">
          맥 큐 이름
          <input
            value={form.queue}
            disabled={form.mode === 'file'}
            onChange={(event) => onChange({ queue: event.target.value })}
            className="min-h-12 rounded-field border-2 border-kraft bg-cream px-3 font-normal disabled:opacity-50"
          />
        </label>
        <Button className="sm:w-auto" disabled={!connected} onClick={onApply}>
          적용
        </Button>
      </div>

      <fieldset className="flex flex-col gap-2">
        <legend className="text-sm font-bold">인쇄 크기 (누르면 바로 적용)</legend>
        <div className="grid gap-2 sm:grid-cols-2">
          {PRINT_LAYOUT_OPTIONS.map((option) => {
            const selected = printer?.layout === option.value;
            return (
              <button
                key={option.value}
                type="button"
                disabled={!connected}
                aria-pressed={selected}
                onClick={() => onLayout(option.value)}
                className={`flex min-h-12 flex-col items-start rounded-field border-2 px-3 py-2 text-left disabled:opacity-50 ${selected ? 'border-postbox-red bg-cream' : 'border-kraft bg-paper'}`}
              >
                <span className="font-bold">
                  {selected ? '✓ ' : ''}
                  {option.label}
                </span>
                <span className="text-xs text-cocoa-soft">{option.description}</span>
              </button>
            );
          })}
        </div>
      </fieldset>

      <fieldset className="flex flex-col gap-2">
        <legend className="text-sm font-bold">용지 (누르면 바로 적용)</legend>
        <div className="grid gap-2 sm:grid-cols-2">
          {PAPER_OPTIONS.map((option) => {
            const selected = printer?.paper === option.value;
            return (
              <button
                key={option.value}
                type="button"
                disabled={!connected}
                aria-pressed={selected}
                onClick={() => onLayout(printer?.layout ?? 'a4', option.value)}
                className={`flex min-h-12 flex-col items-start rounded-field border-2 px-3 py-2 text-left disabled:opacity-50 ${selected ? 'border-postbox-red bg-cream' : 'border-kraft bg-paper'}`}
              >
                <span className="font-bold">
                  {selected ? '✓ ' : ''}
                  {option.label}
                </span>
                <span className="text-xs text-cocoa-soft">{option.description}</span>
              </button>
            );
          })}
        </div>
      </fieldset>

      <PrinterResult printer={printer} />
      {message && <p className="text-sm text-cocoa-soft">{message}</p>}
    </section>
  );
}

function PrinterResult({ printer }: { printer: DevicePrinterStatus | null }) {
  if (!printer) return <p className="text-sm text-cocoa-soft">아직 우체통이 알려 준 프린터 상태가 없어요</p>;
  const where = printer.mode === 'cups' ? `맥 ${printer.host ?? '?'} / ${printer.queue ?? '?'}` : printer.mode;
  const layout = printer.layout === 'a4' ? 'A4 꽉 차게' : printer.layout === 'receipt' ? '영수증 모양' : '알 수 없음';
  const paper = printer.paper === 'roll' ? '롤지' : printer.paper === 'a4' ? 'A4 낱장' : '용지 알 수 없음';
  let result: string;
  if (!printer.ok) result = `❌ 적용 실패: ${printer.error ?? '알 수 없음'}`;
  else if (printer.reachable === false) result = '❌ 맥에 연결 안 됨 (631)';
  else if (printer.reachable) result = '✅ 연결됨';
  else result = '✅ 적용됨';
  return (
    <p className="text-base">
      <span className="font-bold">{result}</span>
      <span className="ml-2 text-sm text-cocoa-soft">
        지금: {where} · {layout} · {paper} · {new Date(printer.updated_at).toLocaleTimeString('ko-KR')}
      </span>
    </p>
  );
}

function readStoredToken(): string {
  try {
    return sessionStorage.getItem(TOKEN_STORAGE_KEY) ?? '';
  } catch {
    return '';
  }
}

function storeToken(token: string) {
  try {
    sessionStorage.setItem(TOKEN_STORAGE_KEY, token);
  } catch {
    // 저장소를 못 쓰는 브라우저면 이번 화면에서만 쓴다.
  }
}
