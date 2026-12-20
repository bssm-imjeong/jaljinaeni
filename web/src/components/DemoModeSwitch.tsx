import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { fetchDemoMode, setDemoMode } from '../api/admin';

/** 시연 모드 켜고 끄기. 켜면 편지가 짝이 아니라 QR을 찍은 그 우체통에서 인쇄된다. */
export function DemoModeSwitch({ token }: { token: string }) {
  const queryClient = useQueryClient();
  const queryKey = ['admin', 'demo-mode', token];
  const demoModeQuery = useQuery({ queryKey, queryFn: () => fetchDemoMode(token) });
  const changeMutation = useMutation({
    mutationFn: (enabled: boolean) => setDemoMode(token, enabled),
    onSuccess: (enabled) => queryClient.setQueryData(queryKey, enabled),
  });

  const enabled = demoModeQuery.data;
  let description = '불러오는 중';
  if (demoModeQuery.isError) description = '시연 모드 상태를 불러오지 못했어요.';
  else if (enabled === true) description = '편지가 QR을 찍은 그 우체통에서 나와요.';
  else if (enabled === false) description = '편지가 짝 우체통에서 나와요.';

  return (
    <section className="flex flex-wrap items-center justify-between gap-3 rounded-card border-2 border-kraft bg-paper px-4 py-3">
      <div>
        <h2 className="text-lg font-bold">시연 모드</h2>
        <p className="text-sm text-cocoa-soft">{description}</p>
        {changeMutation.isError && (
          <p role="alert" className="text-sm font-bold text-postbox-red">
            바꾸지 못했어요. 다시 눌러 주세요.
          </p>
        )}
      </div>
      <button
        type="button"
        role="switch"
        aria-checked={enabled === true}
        aria-label="시연 모드"
        disabled={enabled === undefined || changeMutation.isPending}
        onClick={() => changeMutation.mutate(!enabled)}
        className={`min-h-12 min-w-28 rounded-field border-2 px-4 font-bold disabled:opacity-50 ${enabled ? 'border-postbox-red bg-postbox-red text-paper' : 'border-kraft bg-cream'}`}
      >
        {enabled ? '켜짐' : '꺼짐'}
      </button>
    </section>
  );
}
