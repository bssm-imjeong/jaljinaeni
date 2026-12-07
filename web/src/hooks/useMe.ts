import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { fetchMe, joinDevice, loginWithGoogle, logout } from '../api/auth';
import { updateNickname } from '../api/users';

export const ME_QUERY_KEY = ['me'];

/** 로그인한 사용자와 등록한 우체통. 로그인하지 않았으면 data가 null이다. */
export function useMe() {
  return useQuery({
    queryKey: ME_QUERY_KEY,
    queryFn: fetchMe,
    staleTime: 60_000,
  });
}

export function useGoogleLogin() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: loginWithGoogle,
    onSuccess: (me) => queryClient.setQueryData(ME_QUERY_KEY, me),
  });
}

export function useLogout() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: logout,
    // 다른 사람이 같은 폰으로 로그인할 수 있으니 받아 둔 편지와 우체통 정보를 모두 지운다.
    onSuccess: () => {
      queryClient.clear();
      queryClient.setQueryData(ME_QUERY_KEY, null);
    },
  });
}

export function useJoinDevice() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: joinDevice,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ME_QUERY_KEY }),
  });
}

export function useUpdateNickname() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: updateNickname,
    onSuccess: (me) => queryClient.setQueryData(ME_QUERY_KEY, me),
  });
}
