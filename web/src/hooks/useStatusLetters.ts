import { useQuery } from '@tanstack/react-query';

import { retryUnlessClientError } from '../api/client';
import { fetchLetters } from '../api/letters';

// 안부 화면은 최근 편지로 안 읽은 편지 수, 마지막 답장, 마지막 읽음을 계산한다.
const STATUS_LETTER_LIMIT = 100;
const STATUS_REFRESH_MS = 30_000;

export function useStatusLetters(deviceId: string) {
  return useQuery({
    queryKey: ['devices', deviceId, 'letters', 'status'],
    queryFn: () => fetchLetters(deviceId, { limit: STATUS_LETTER_LIMIT }),
    enabled: deviceId.length > 0,
    refetchInterval: STATUS_REFRESH_MS,
    retry: retryUnlessClientError,
  });
}
