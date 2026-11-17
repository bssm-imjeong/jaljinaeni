import { useQuery } from '@tanstack/react-query';

import { getErrorStatus } from '../api/client';
import { fetchDevice } from '../api/devices';

export function useDevice(deviceId: string) {
  return useQuery({
    queryKey: ['devices', deviceId],
    queryFn: () => fetchDevice(deviceId),
    enabled: deviceId.length > 0,
    // 없는 우체통(404)은 다시 시도해도 같으므로 바로 안내 화면을 보여준다.
    retry: (failureCount, error) => getErrorStatus(error) !== 404 && failureCount < 2,
  });
}
