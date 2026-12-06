import { useMemo, useState, type ChangeEvent, type FormEvent } from 'react';
import { Link, useLocation, useSearchParams } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { isAxiosError } from 'axios';
import { ArrowLeft, Loader2, Music, Play, Square, Upload } from 'lucide-react';

import { createLocalApiClient, DEFAULT_LOCAL_API_URL, type SoundStatus } from '../api/localDevice';
import { Button } from '../components/Button';

/**
 * /device/:deviceId/sound-test 스피커 테스트 화면.
 * mp3 파일이나 유튜브 링크를 파이 에이전트 로컬 API(?local=)로 보내고, 파이에서 mpg123으로 튼다.
 * 브라우저에서는 재생하지 않는다.
 */
export function SoundTestPage() {
  const [searchParams] = useSearchParams();
  const { search } = useLocation();
  const localApiUrl = searchParams.get('local') || DEFAULT_LOCAL_API_URL;
  const api = useMemo(() => createLocalApiClient(localApiUrl), [localApiUrl]);
  const queryClient = useQueryClient();
  const queryKey = ['sound', localApiUrl];

  const soundQuery = useQuery({ queryKey, queryFn: api.fetchSound, refetchInterval: 1_500 });
  const sound = soundQuery.data;

  const [message, setMessage] = useState('');
  const [youtubeUrl, setYoutubeUrl] = useState('');
  const [downloading, setDownloading] = useState(false);

  async function run(action: () => Promise<SoundStatus>) {
    try {
      queryClient.setQueryData(queryKey, await action());
      setMessage('');
    } catch (error) {
      const detail = isAxiosError(error) ? error.response?.data?.detail : undefined;
      setMessage(detail ?? `에이전트(${localApiUrl})에 연결하지 못했어요`);
    }
  }

  async function handleUpload(event: ChangeEvent<HTMLInputElement>) {
    for (const file of Array.from(event.target.files ?? [])) {
      await run(() => api.uploadSound(file));
    }
    event.target.value = '';
  }

  async function handleYoutube(event: FormEvent) {
    event.preventDefault();
    if (!youtubeUrl.trim()) return;
    setDownloading(true);
    await run(() => api.playYoutube(youtubeUrl));
    setDownloading(false);
    setYoutubeUrl('');
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-lg flex-col gap-4 bg-cream p-6 text-cocoa">
      <Link
        to={{ pathname: '..', search }}
        relative="path"
        className="inline-flex min-h-12 items-center gap-2 self-start rounded-full bg-paper px-4 text-lg font-bold"
      >
        <ArrowLeft size={22} aria-hidden /> 우체통 화면으로
      </Link>
      <h1 className="font-display text-3xl">스피커 소리 테스트</h1>

      <form onSubmit={handleYoutube} className="flex flex-col gap-2">
        <input
          type="url"
          value={youtubeUrl}
          onChange={(event) => setYoutubeUrl(event.target.value)}
          placeholder="유튜브 링크 붙여넣기"
          className="min-h-14 rounded-card border-2 border-kraft bg-paper px-4 text-lg"
        />
        <Button type="submit" disabled={downloading}>
          {downloading ? <Loader2 size={20} className="animate-spin" aria-hidden /> : <Music size={20} aria-hidden />}
          {downloading ? '받는 중… (몇십 초)' : '유튜브 틀기'}
        </Button>
      </form>

      <label className="flex min-h-14 cursor-pointer items-center justify-center gap-2 rounded-card border-2 border-kraft bg-paper text-lg font-extrabold">
        <Upload size={22} aria-hidden /> mp3 올리기
        <input type="file" accept=".mp3,audio/mpeg" multiple className="hidden" onChange={handleUpload} />
      </label>

      <p className="text-lg font-bold">{sound?.playing ? `▶ 재생 중: ${sound.current}` : '멈춤'}</p>
      {sound?.error && <p className="text-postbox-red">오류: {sound.error}</p>}
      {soundQuery.isError && <p className="text-postbox-red">에이전트({localApiUrl})에 연결하지 못했어요</p>}
      {message && <p className="text-postbox-red">{message}</p>}

      <Button onClick={() => run(api.stopSound)}>
        <Square size={20} aria-hidden /> 정지
      </Button>

      <label className="flex items-center gap-3 text-lg">
        볼륨
        <input
          type="range"
          min={0}
          max={100}
          defaultValue={80}
          onChange={(event) => run(() => api.setSoundVolume(Number(event.target.value)))}
          className="flex-1"
        />
        <span className="w-12 text-right">{sound?.volume ?? 80}%</span>
      </label>

      <ul className="flex flex-col gap-2">
        {sound?.files.map((name) => (
          <li key={name}>
            <Button variant="secondary" onClick={() => run(() => api.playSound(name))}>
              <Play size={20} aria-hidden /> {name}
            </Button>
          </li>
        ))}
        {sound && sound.files.length === 0 && <li>받은 파일이 없어요</li>}
      </ul>
    </main>
  );
}
