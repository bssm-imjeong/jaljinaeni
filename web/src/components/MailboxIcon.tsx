interface MailboxIconProps {
  size?: number;
  className?: string;
}

/** 잘지내니 심볼: 분홍 우체통에 편지 넣는 구멍과 빨간 하트 (피그마 로고·편지 보냄 화면) */
export function MailboxIcon({ size = 32, className }: MailboxIconProps) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 64 64"
      aria-hidden
      focusable="false"
      className={className}
    >
      <path
        d="M6 30C6 15.6 17.6 6 32 6s26 9.6 26 24v24a6 6 0 0 1-6 6H12a6 6 0 0 1-6-6z"
        fill="var(--color-letter-pink)"
      />
      <rect x="20" y="17" width="24" height="4" rx="2" fill="var(--color-paper)" />
      <path
        d="M32 50s-12-7.4-12-15.2a6.2 6.2 0 0 1 12-2.3 6.2 6.2 0 0 1 12 2.3C44 42.6 32 50 32 50z"
        fill="var(--color-postbox-red)"
      />
    </svg>
  );
}
