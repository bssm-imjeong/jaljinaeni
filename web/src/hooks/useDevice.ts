import { useQuery } from '@tanstack/react-query';

import { getErrorStatus } from '../api/client';
import { fetchDevice } from '../api/devices';

/** refetchIntervalMs를 주면 그 간격으로 다시 가져온다 (안부 화면의 연결 상태). */
export function useDevice(deviceId: string, refetchIntervalMs?: number) {
  return useQuery({
    queryKey: ['devices', deviceId],
    queryFn: () => fetchDevice(deviceId),
    enabled: deviceId.length > 0,
    refetchInterval: refetchIntervalMs ?? false,
    // 없는 우체통(404)은 다시 시도해도 같으므로 바로 안내 화면을 보여준다.
    retry: (failureCount, error) => getErrorStatus(error) !== 404 && failureCount < 2,
  });
}
