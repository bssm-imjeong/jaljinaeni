import type { ReactNode } from 'react';

import { PageLayout } from './PageLayout';

interface MessageScreenProps {
  icon: ReactNode;
  title: string;
  description?: string;
  action?: ReactNode;
}

/** 로딩, 에러, 없는 우체통 같은 안내 화면 */
export function MessageScreen({ icon, title, description, action }: MessageScreenProps) {
  return (
    <PageLayout>
      <div className="flex flex-1 flex-col items-center justify-center gap-4 text-center">
        <div className="text-letter-pink">{icon}</div>
        <h1 className="font-display text-[28px] leading-[1.3]">{title}</h1>
        {description && <p className="text-base leading-[1.6] text-cocoa-soft">{description}</p>}
        {action && <div className="mt-4 w-full">{action}</div>}
      </div>
    </PageLayout>
  );
}
