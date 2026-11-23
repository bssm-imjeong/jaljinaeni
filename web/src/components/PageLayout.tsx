import type { ReactNode } from 'react';

interface PageLayoutProps {
  children: ReactNode;
}

/** 모바일 기준 최대 480px 폭으로 가운데에 놓는 기본 틀 */
export function PageLayout({ children }: PageLayoutProps) {
  return (
    <div className="min-h-dvh bg-cream">
      <main className="mx-auto flex min-h-dvh w-full max-w-[480px] flex-col px-5 pt-8 pb-10">
        {children}
      </main>
    </div>
  );
}
