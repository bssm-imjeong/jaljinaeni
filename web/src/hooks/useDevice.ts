import { useQuery } from '@tanstack/react-query';

import { retryUnlessClientError } from '../api/client';
import { fetchDevice } from '../api/devices';

/** refetchIntervalMs를 주면 그 간격으로 다시 가져온다 (안부 화면의 연결 상태). */
export function useDevice(deviceId: string, refetchIntervalMs?: number) {
  return useQuery({
    queryKey: ['devices', deviceId],
    queryFn: () => fetchDevice(deviceId),
    enabled: deviceId.length > 0,
    refetchInterval: refetchIntervalMs ?? false,
    retry: retryUnlessClientError,
  });
}
