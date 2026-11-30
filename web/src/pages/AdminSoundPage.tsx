import { useState, type FormEvent } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { isAxiosError } from 'axios';
import { Loader2, Music, Play, Square } from 'lucide-react';

import { fetchSoundStatus, sendSoundCommand, type SoundCommand } from '../api/admin';
import { Button } from '../components/Button';

// /admin과 같은 저장소 키라서 /admin에서 넣은 토큰을 그대로 쓴다.
const TOKEN_STORAGE_KEY = 'jaljinaeni.adminToken';
const DEFAULT_DEVICE_ID = 'mailbox-v0.0.1';

/**
 * /admin/sound 스피커 소리 테스트 (관리자).
 * 폰·노트북에서 누르면 서버 → WebSocket(sound_command) → 우체통 파이에서 mpg123으로 튼다.
 */
export function AdminSoundPage() {
  const [token, setToken] = useState(() => readStoredToken());
  const [tokenInput, setTokenInput] = useState('');
  const [deviceId, setDeviceId] = useState(DEFAULT_DEVICE_ID);
  const [youtubeUrl, setYoutubeUrl] = useState('');
  const [message, setMessage] = useState('');
  const queryClient = useQueryClient();

  const statusQuery = useQuery({
    queryKey: ['admin', 'sound', token, deviceId],
    queryFn: () => fetchSoundStatus(token, deviceId),
    enabled: Boolean(token && deviceId),
    refetchInterval: 2_000,
  });
  const connected = statusQuery.data?.connected ?? false;
  const sound = statusQuery.data?.status ?? null;

  async function send(command: SoundCommand) {
    try {
      await sendSoundCommand(token, deviceId, command);
      setMessage('');
      setTimeout(() => queryClient.invalidateQueries({ queryKey: ['admin', 'sound'] }), 500);
    } catch (error) {
      const detail = isAxiosError(error) ? error.response?.data?.detail : undefined;
      setMessage(typeof detail === 'string' ? detail : '보내지 못했어요');
    }
  }

  function handleToken(event: FormEvent) {
    event.preventDefault();
    if (!tokenInput.trim()) return;
    storeToken(tokenInput.trim());
    setToken(tokenInput.trim());
  }

  function handleYoutube(event: FormEvent) {
    event.preventDefault();
    if (!youtubeUrl.trim()) return;
    send({ action: 'youtube', url: youtubeUrl.trim() });
    setYoutubeUrl('');
  }

  if (!token) {
    return (
      <main className="mx-auto flex min-h-dvh max-w-md flex-col justify-center gap-4 px-5">
        <h1 className="font-display text-3xl">스피커 소리 테스트</h1>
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

  const unauthorized = isAxiosError(statusQuery.error) && statusQuery.error.response?.status === 401;

  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col gap-4 px-5 py-8">
      <h1 className="font-display text-3xl">스피커 소리 테스트</h1>

      <label className="flex flex-col gap-1 font-bold">
        우체통 ID
        <input
          value={deviceId}
          onChange={(event) => setDeviceId(event.target.value.trim())}
          className="min-h-12 rounded-field border-2 border-kraft bg-paper px-4 font-normal"
        />
      </label>
      <p className={connected ? 'font-bold' : 'font-bold text-postbox-red'}>
        {unauthorized ? '관리자 토큰이 맞지 않아요' : connected ? '● 우체통 연결됨' : '○ 우체통이 서버에 연결돼 있지 않아요'}
      </p>

      <form onSubmit={handleYoutube} className="flex flex-col gap-2">
        <input
          type="url"
          value={youtubeUrl}
          onChange={(event) => setYoutubeUrl(event.target.value)}
          placeholder="유튜브 링크 붙여넣기"
          className="min-h-12 rounded-field border-2 border-kraft bg-paper px-4"
        />
        <Button type="submit" disabled={!connected || sound?.busy}>
          {sound?.busy ? <Loader2 size={20} className="animate-spin" aria-hidden /> : <Music size={20} aria-hidden />}
          {sound?.busy ? '파이가 받는 중… (몇십 초)' : '유튜브 틀기'}
        </Button>
      </form>

      <p className="text-lg font-bold">{sound?.playing ? `▶ 재생 중: ${sound.current}` : '멈춤'}</p>
      {sound?.error && <p className="text-postbox-red">오류: {sound.error}</p>}
      {message && <p className="text-postbox-red">{message}</p>}

      <Button onClick={() => send({ action: 'stop' })} disabled={!connected}>
        <Square size={20} aria-hidden /> 정지
      </Button>

      <label className="flex items-center gap-3">
        볼륨
        <input
          type="range"
          min={0}
          max={100}
          defaultValue={80}
          disabled={!connected}
          onChange={(event) => send({ action: 'volume', volume: Number(event.target.value) })}
          className="flex-1"
        />
        <span className="w-12 text-right">{sound?.volume ?? 80}%</span>
      </label>

      {connected && !sound && (
        <Button variant="secondary" onClick={() => send({ action: 'status' })}>
          파일 목록 불러오기
        </Button>
      )}
      <ul className="flex flex-col gap-2">
        {sound?.files.map((name) => (
          <li key={name}>
            <Button variant="secondary" onClick={() => send({ action: 'play', name })} disabled={!connected}>
              <Play size={20} aria-hidden /> {name}
            </Button>
          </li>
        ))}
      </ul>
    </main>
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
