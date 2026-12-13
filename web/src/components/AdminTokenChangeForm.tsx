import { zodResolver } from '@hookform/resolvers/zod';
import { useMutation } from '@tanstack/react-query';
import { Loader2 } from 'lucide-react';
import { useForm } from 'react-hook-form';
import { z } from 'zod';

import { changeAdminToken } from '../api/admin';
import { getErrorStatus } from '../api/client';
import { Button } from './Button';
import { TextField } from './TextField';

// docs/API.md PUT /api/admin/token 의 제한과 같게 둔다.
const TOKEN_MIN_LENGTH = 16;
const TOKEN_MAX_LENGTH = 200;

const tokenChangeSchema = z
  .object({
    newToken: z
      .string()
      .min(TOKEN_MIN_LENGTH, `${TOKEN_MIN_LENGTH}자 이상으로 정해 주세요`)
      .max(TOKEN_MAX_LENGTH, `${TOKEN_MAX_LENGTH}자까지 쓸 수 있어요`)
      .refine((value) => value === value.trim(), '앞뒤에 빈칸을 넣을 수 없어요'),
    confirmToken: z.string(),
  })
  .refine((form) => form.newToken === form.confirmToken, {
    path: ['confirmToken'],
    message: '두 칸이 같지 않아요',
  });

type TokenChangeForm = z.infer<typeof tokenChangeSchema>;

interface AdminTokenChangeFormProps {
  currentToken: string;
  /** 서버에 저장된 뒤 불린다. 이 화면이 쓰는 토큰을 새 토큰으로 바꿔야 한다. */
  onChanged: (newToken: string) => void;
  onCancel: () => void;
}

/** 관리자 토큰 바꾸기. 지금 토큰으로 확인하고, 새 토큰을 두 번 받아 서버에 저장한다. */
export function AdminTokenChangeForm({ currentToken, onChanged, onCancel }: AdminTokenChangeFormProps) {
  const changeMutation = useMutation({
    mutationFn: (newToken: string) => changeAdminToken(currentToken, newToken),
  });
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<TokenChangeForm>({
    resolver: zodResolver(tokenChangeSchema),
    defaultValues: { newToken: '', confirmToken: '' },
  });

  const onSubmit = (form: TokenChangeForm) => {
    changeMutation.mutate(form.newToken, { onSuccess: () => onChanged(form.newToken) });
  };

  const errorStatus = changeMutation.isError ? getErrorStatus(changeMutation.error) : undefined;

  return (
    <form
      onSubmit={handleSubmit(onSubmit)}
      noValidate
      className="flex flex-col gap-4 rounded-card border-2 border-kraft bg-paper p-5"
    >
      <h2 className="text-xl font-extrabold">관리자 토큰 바꾸기</h2>
      <p className="text-sm text-cocoa-soft">
        바꾸면 이전 토큰은 바로 못 써요. 다른 곳에 열린 관리자 화면도 새 토큰으로 다시 들어가야 해요.
      </p>
      <TextField
        id="new-admin-token"
        label="새 토큰"
        type="password"
        autoComplete="new-password"
        hint="예: 터미널에서 openssl rand -hex 24"
        error={errors.newToken?.message}
        {...register('newToken')}
      />
      <TextField
        id="confirm-admin-token"
        label="새 토큰 한 번 더"
        type="password"
        autoComplete="new-password"
        error={errors.confirmToken?.message}
        {...register('confirmToken')}
      />

      {changeMutation.isError && (
        <p role="alert" className="rounded-card border-2 border-postbox-red bg-paper p-4 text-base">
          {errorStatus === 401
            ? '지금 토큰이 맞지 않아요. 나가기를 누르고 다시 들어와 주세요'
            : '새 토큰을 저장하지 못했어요. 다시 시도해 주세요'}
        </p>
      )}

      <div className="flex gap-2">
        <Button type="submit" disabled={changeMutation.isPending}>
          {changeMutation.isPending ? <Loader2 size={20} className="animate-spin" aria-hidden /> : null}
          바꾸기
        </Button>
        <Button variant="secondary" onClick={onCancel}>
          그만두기
        </Button>
      </div>
    </form>
  );
}
