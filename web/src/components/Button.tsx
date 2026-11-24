import type { ButtonHTMLAttributes } from 'react';

type ButtonVariant = 'primary' | 'secondary';

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
}

// 피그마: 주요 버튼은 우체통 레드에 흰 글자, 보조 버튼은 흰 바탕에 크라프트 테두리
const VARIANT_CLASS_NAMES: Record<ButtonVariant, string> = {
  primary: 'bg-postbox-red text-paper',
  secondary: 'border-2 border-kraft bg-paper text-cocoa',
};

export function Button({ className = '', type = 'button', variant = 'primary', ...props }: ButtonProps) {
  return (
    <button
      type={type}
      className={`flex min-h-14 w-full items-center justify-center gap-2 rounded-card px-5 text-lg font-extrabold transition-opacity active:opacity-80 disabled:cursor-not-allowed disabled:opacity-50 focus-visible:outline-3 focus-visible:outline-offset-2 focus-visible:outline-letter-pink ${VARIANT_CLASS_NAMES[variant]} ${className}`}
      {...props}
    />
  );
}
