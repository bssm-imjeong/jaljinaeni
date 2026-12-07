import { forwardRef, type InputHTMLAttributes } from 'react';

interface TextFieldProps extends InputHTMLAttributes<HTMLInputElement> {
  id: string;
  label: string;
  /** 칸 아래 작은 설명 */
  hint?: string;
  error?: string;
}

/** 이름표, 한 줄 입력칸, 설명, 오류를 묶은 입력칸. React Hook Form의 register를 그대로 펼쳐 넣는다. */
export const TextField = forwardRef<HTMLInputElement, TextFieldProps>(function TextField(
  { id, label, hint, error, className = '', ...inputProps },
  ref,
) {
  const describedBy = [hint ? `${id}_hint` : null, error ? `${id}_error` : null].filter(Boolean).join(' ');
  return (
    <div className={`flex flex-col gap-2 ${className}`}>
      <label htmlFor={id} className="text-base leading-[1.4] font-extrabold">
        {label}
      </label>
      <input
        id={id}
        ref={ref}
        type="text"
        aria-invalid={error ? 'true' : 'false'}
        aria-describedby={describedBy || undefined}
        className="min-h-13 rounded-field border-2 border-kraft bg-paper px-4 text-lg outline-none placeholder:text-cocoa-soft focus:border-letter-pink"
        {...inputProps}
      />
      {hint && (
        <p id={`${id}_hint`} className="text-[13px] text-cocoa-soft">
          {hint}
        </p>
      )}
      {error && (
        <p id={`${id}_error`} role="alert" className="text-sm text-postbox-red">
          {error}
        </p>
      )}
    </div>
  );
});
