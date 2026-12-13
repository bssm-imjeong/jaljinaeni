import { useMemo } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { createLocalApiClient, type PressResult, type QuickReply } from '../api/localDevice';

// 편지가 오면 2초 안에 화면이 바뀌게 자주 묻는다. 같은 기계라 부담이 없다.
const STATUS_REFRESH_MS = 2_000;

export function useLocalApiClient(baseURL: string) {
  return useMemo(() => createLocalApiClient(baseURL), [baseURL]);
}

export function useLocalStatus(baseURL: string) {
  const client = useLocalApiClient(baseURL);
  return useQuery({
    queryKey: ['local-status', baseURL],
    queryFn: () => client.fetchStatus(),
    refetchInterval: STATUS_REFRESH_MS,
    // 에이전트가 다시 켜지는 중일 수 있으니 계속 다시 묻는다.
    refetchIntervalInBackground: true,
    retry: false,
  });
}

/** 공공장소 우체통 [편지 받기] */
export function useStartPickup(baseURL: string) {
  const client = useLocalApiClient(baseURL);
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => client.startPickup(),
    onSettled: () => queryClient.invalidateQueries({ queryKey: ['local-status', baseURL] }),
  });
}

export type MailboxPress =
  | { kind: 'quick-reply'; reply: QuickReply }
  | { kind: 'reply-sender'; residentId: number | null }
  | { kind: 'read' }
  | { kind: 'paper-loaded' };

export function useMailboxPress(baseURL: string) {
  const client = useLocalApiClient(baseURL);
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async (press: MailboxPress): Promise<PressResult> => {
      if (press.kind === 'quick-reply') return client.pressQuickReply(press.reply);
      if (press.kind === 'reply-sender') return client.chooseReplySender(press.residentId);
      if (press.kind === 'read') return client.pressRead();
      await client.retryPrinter();
      return 'sent';
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey: ['local-status', baseURL] }),
  });
}
