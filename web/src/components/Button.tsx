import type { ButtonHTMLAttributes } from 'react';

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement>;

export function Button({ className = '', type = 'button', ...props }: ButtonProps) {
  return (
    <button
      type={type}
      className={`flex min-h-14 w-full items-center justify-center gap-2 rounded-card bg-letter-pink px-5 font-display text-xl text-cocoa transition-opacity active:opacity-80 disabled:cursor-not-allowed disabled:opacity-50 ${className}`}
      {...props}
    />
  );
}
