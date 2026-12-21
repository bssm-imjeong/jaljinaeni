import { apiClient } from './client';

/** 비상용 관리자 토큰이 있으면 X-Admin-Token으로 보낸다. 없으면 구글 관리자 로그인 쿠키로 확인한다. */
function adminHeaders(adminToken: string): Record<string, string> {
  return adminToken ? { 'X-Admin-Token': adminToken } : {};
}

/** GET /api/admin/me: 어떻게 관리자로 들어왔는지 */
export interface AdminMe {
  via: 'google' | 'token';
  /** 구글 로그인일 때 그 이메일 */
  email: string | null;
}

export async function fetchAdminMe(adminToken: string): Promise<AdminMe> {
  const response = await apiClient.get<AdminMe>('/api/admin/me', { headers: adminHeaders(adminToken) });
  return response.data;
}

/** 우체통이 3번 다시 해도 안 돼서 포기한 오류 (GET /api/admin/device-errors) */
export interface DeviceError {
  id: number;
  device_id: string;
  letter_id: number | null;
  code: string;
  detail: string | null;
  attempts: number | null;
  created_at: string;
}

export async function fetchDeviceErrors(adminToken: string, limit = 100): Promise<DeviceError[]> {
  const response = await apiClient.get<{ errors: DeviceError[] }>('/api/admin/device-errors', {
    params: { limit },
    headers: adminHeaders(adminToken),
  });
  return response.data.errors;
}

/** 편지를 쓴 계정 수와 그 편지 수 (GET /api/admin/letter-stats). 버튼 답장은 세지 않는다. */
export interface LetterStats {
  writers: number;
  letters: number;
}

export async function fetchLetterStats(adminToken: string): Promise<LetterStats> {
  const response = await apiClient.get<LetterStats>('/api/admin/letter-stats', { headers: adminHeaders(adminToken) });
  return response.data;
}

/** 시연 모드: 켜면 편지가 짝이 아니라 QR을 찍은 그 우체통에서 인쇄된다 (/api/admin/demo-mode) */
export async function fetchDemoMode(adminToken: string): Promise<boolean> {
  const response = await apiClient.get<{ enabled: boolean }>('/api/admin/demo-mode', {
    headers: adminHeaders(adminToken),
  });
  return response.data.enabled;
}

export async function setDemoMode(adminToken: string, enabled: boolean): Promise<boolean> {
  const response = await apiClient.put<{ enabled: boolean }>(
    '/api/admin/demo-mode',
    { enabled },
    { headers: adminHeaders(adminToken) },
  );
  return response.data.enabled;
}

export type SelfTestStepName = 'screen' | 'printer' | 'sound' | 'flag' | 'led' | 'buzzer' | 'buttons';

/** 우체통 테스트 (/api/admin/devices/{id}/self-test) */
export interface SelfTestStatus {
  test_id: string;
  running: boolean;
  steps: { name: SelfTestStepName; state: 'running' | 'ok' | 'failed'; detail: string | null }[];
}

export interface SelfTestStatusResponse {
  connected: boolean;
  status: SelfTestStatus | null;
}

/** 테스트를 시작하고 이번 테스트 번호를 돌려준다 */
export async function startSelfTest(adminToken: string, deviceId: string): Promise<string> {
  const response = await apiClient.post<{ test_id: string }>(
    `/api/admin/devices/${encodeURIComponent(deviceId)}/self-test`,
    null,
    { headers: adminHeaders(adminToken) },
  );
  return response.data.test_id;
}

export async function fetchSelfTestStatus(adminToken: string, deviceId: string): Promise<SelfTestStatusResponse> {
  const response = await apiClient.get<SelfTestStatusResponse>(
    `/api/admin/devices/${encodeURIComponent(deviceId)}/self-test`,
    { headers: adminHeaders(adminToken) },
  );
  return response.data;
}

/** 관리자 토큰 바꾸기 (PUT /api/admin/token). 성공하면 이전 토큰은 바로 못 쓴다. */
export async function changeAdminToken(adminToken: string, newToken: string): Promise<void> {
  await apiClient.put('/api/admin/token', { new_token: newToken }, { headers: adminHeaders(adminToken) });
}

/** 우체통이 마지막으로 알려 준 스피커 상태 */
export interface DeviceSoundStatus {
  files: string[];
  playing: boolean;
  current: string | null;
  volume: number;
  error: string;
  /** 유튜브를 받는 중 */
  busy: boolean;
}

export interface SoundStatusResponse {
  connected: boolean;
  status: DeviceSoundStatus | null;
}

export type SoundCommand =
  | { action: 'youtube'; url: string }
  | { action: 'play'; name: string }
  | { action: 'stop' }
  | { action: 'volume'; volume: number }
  | { action: 'status' };

export async function fetchSoundStatus(adminToken: string, deviceId: string): Promise<SoundStatusResponse> {
  const response = await apiClient.get<SoundStatusResponse>(
    `/api/admin/devices/${encodeURIComponent(deviceId)}/sound`,
    { headers: adminHeaders(adminToken) },
  );
  return response.data;
}

export async function sendSoundCommand(adminToken: string, deviceId: string, command: SoundCommand): Promise<void> {
  await apiClient.post(`/api/admin/devices/${encodeURIComponent(deviceId)}/sound`, command, {
    headers: adminHeaders(adminToken),
  });
}

/** 프린터 설정 (POST /api/admin/devices/{id}/printer). cups면 맥 주소와 맥의 큐 이름이 필요하다 */
export type PrinterCommand = { mode: 'cups'; host: string; queue: string } | { mode: 'file' };

/** 인쇄 크기: receipt = 58mm 감열지 모양(A4에서는 13cm 폭), a4 = A4 한 장 꽉 차게 */
export type PrintLayout = 'receipt' | 'a4';

/** 용지: a4 = A4 낱장, roll = A4 폭 롤지(내용 길이만큼만 쓴다), narrow57·narrow37 = 프린터 가운데에 넣은 57mm·37mm 감열 롤 */
export type PrintPaper = 'a4' | 'roll' | 'narrow57' | 'narrow37';

/** 우체통이 마지막으로 알려 준 프린터 상태 */
export interface DevicePrinterStatus {
  mode: 'cups' | 'file' | 'escpos';
  host: string | null;
  queue: string | null;
  /** 예전 에이전트는 보내지 않는다 */
  layout?: PrintLayout;
  paper?: PrintPaper;
  /** 마지막 설정 바꾸기가 성공했는지 */
  ok: boolean;
  /** 맥 631 포트에 닿는지. 맥 주소가 없으면 null */
  reachable: boolean | null;
  error: string | null;
  updated_at: string;
}

export interface PrinterStatusResponse {
  connected: boolean;
  status: DevicePrinterStatus | null;
}

export async function fetchPrinterStatus(adminToken: string, deviceId: string): Promise<PrinterStatusResponse> {
  const response = await apiClient.get<PrinterStatusResponse>(
    `/api/admin/devices/${encodeURIComponent(deviceId)}/printer`,
    { headers: adminHeaders(adminToken) },
  );
  return response.data;
}

export async function sendPrinterCommand(adminToken: string, deviceId: string, command: PrinterCommand): Promise<void> {
  await apiClient.post(`/api/admin/devices/${encodeURIComponent(deviceId)}/printer`, command, {
    headers: adminHeaders(adminToken),
  });
}

/** 인쇄 크기 바꾸기 (POST /api/admin/devices/{id}/print-layout). 다음 편지부터 바뀐다 */
export async function sendPrintLayoutCommand(
  adminToken: string,
  deviceId: string,
  layout: PrintLayout,
  paper?: PrintPaper,
): Promise<void> {
  await apiClient.post(
    `/api/admin/devices/${encodeURIComponent(deviceId)}/print-layout`,
    paper ? { layout, paper } : { layout },
    { headers: adminHeaders(adminToken) },
  );
}

/** 지금 안 되는 우체통 프린터 (GET /api/admin/printer-problems) */
export interface PrinterProblem {
  device_id: string;
  /** 끊기기 시작한 시각 */
  since: string;
  host: string | null;
  error: string | null;
}

export async function fetchPrinterProblems(adminToken: string): Promise<PrinterProblem[]> {
  const response = await apiClient.get<{ problems: PrinterProblem[] }>('/api/admin/printer-problems', {
    headers: adminHeaders(adminToken),
  });
  return response.data.problems;
}

/** 맥이 마지막으로 알려 준 프린터 주소 (GET /api/admin/print-host). 아직 없으면 host가 null */
export interface ReportedPrintHost {
  host: string | null;
  queue: string | null;
  reported_at: string | null;
}

export async function fetchReportedPrintHost(adminToken: string): Promise<ReportedPrintHost> {
  const response = await apiClient.get<ReportedPrintHost>('/api/admin/print-host', {
    headers: adminHeaders(adminToken),
  });
  return response.data;
}
