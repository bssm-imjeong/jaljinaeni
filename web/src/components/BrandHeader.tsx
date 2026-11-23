import { MailboxIcon } from './MailboxIcon';

/** 화면 맨 위 로고 (피그마 가족 웹 상단) */
export function BrandHeader() {
  return (
    <header className="mb-5 flex items-center gap-2">
      <span className="flex size-9 items-center justify-center rounded-[10px] bg-pink-soft">
        <MailboxIcon size={24} />
      </span>
      <span className="font-display text-2xl leading-none text-cocoa">잘지내니</span>
    </header>
  );
}
