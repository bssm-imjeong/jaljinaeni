import { useMutation, useQueryClient } from '@tanstack/react-query';

import { createLetter } from '../api/letters';
import type { CreateLetterRequest } from '../api/types';

interface CreateLetterVariables {
  deviceId: string;
  request: CreateLetterRequest;
}

export function useCreateLetter() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ deviceId, request }: CreateLetterVariables) => createLetter(deviceId, request),
    onSuccess: (letter) => {
      // 편지 상태 화면이 바로 그릴 수 있게 응답을 캐시에 넣어 둔다 (useLetter와 같은 키).
      queryClient.setQueryData(['letters', letter.id], letter);
    },
  });
}
