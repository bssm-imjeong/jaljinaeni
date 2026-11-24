import { useInfiniteQuery } from '@tanstack/react-query';

import { getErrorStatus } from '../api/client';
import { fetchLetters } from '../api/letters';

/** 한 번에 가져오는 편지 수. "더 보기"를 누르면 그다음 묶음을 가져온다. */
export const INBOX_PAGE_SIZE = 20;

// 새 편지와 읽음 상태가 화면에 반영되도록 주기적으로 다시 가져온다.
const INBOX_REFRESH_MS = 10_000;

export function useInboxLetters(deviceId: string) {
  return useInfiniteQuery({
    queryKey: ['devices', deviceId, 'letters'],
    queryFn: ({ pageParam }) =>
      fetchLetters(deviceId, { limit: INBOX_PAGE_SIZE, before: pageParam }),
    initialPageParam: undefined as number | undefined,
    // 꽉 찬 묶음이 왔으면 더 있을 수 있으니 마지막 편지 ID를 다음 before로 쓴다.
    getNextPageParam: (lastPage) =>
      lastPage.letters.length < INBOX_PAGE_SIZE ? undefined : lastPage.letters.at(-1)?.id,
    enabled: deviceId.length > 0,
    refetchInterval: INBOX_REFRESH_MS,
    retry: (failureCount, error) => getErrorStatus(error) !== 404 && failureCount < 2,
  });
}
