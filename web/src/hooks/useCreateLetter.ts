import { useMutation, useQueryClient } from '@tanstack/react-query';

import { createLetter } from '../api/letters';

export function useCreateLetter() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: createLetter,
    onSuccess: (letter) => {
      queryClient.setQueryData(['letters', letter.id], letter);
    },
  });
}
