import { useQuery } from '@tanstack/react-query';

import { getErrorStatus } from '../api/client';
import { fetchLetter } from '../api/letters';

// docs/API.md: 편지 상태 화면은 5초마다 상태를 다시 가져온다.
const LETTER_STATUS_REFRESH_MS = 5_000;

export function useLetter(letterId: number) {
  return useQuery({
    queryKey: ['letters', letterId],
    queryFn: () => fetchLetter(letterId),
    enabled: Number.isInteger(letterId) && letterId > 0,
    // 읽음이 되면 더 바뀔 게 없으므로 그만 가져온다.
    refetchInterval: (query) =>
      query.state.data?.status === 'read' ? false : LETTER_STATUS_REFRESH_MS,
    retry: (failureCount, error) => getErrorStatus(error) !== 404 && failureCount < 2,
  });
}
