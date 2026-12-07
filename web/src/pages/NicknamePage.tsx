import { zodResolver } from '@hookform/resolvers/zod';
import { Loader2 } from 'lucide-react';
import { useForm } from 'react-hook-form';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { z } from 'zod';

import type { Me } from '../api/types';
import { BrandHeader } from '../components/BrandHeader';
import { Button } from '../components/Button';
import { PageLayout } from '../components/PageLayout';
import { RequireLogin } from '../components/RequireLogin';
import { TextField } from '../components/TextField';
import { useUpdateNickname } from '../hooks/useMe';
import { safeNextPath } from '../lib/safeNextPath';

// docs/API.md PATCH /api/users/me 의 제한과 같게 둔다.
const NICKNAME_MAX_LENGTH = 20;

const nicknameSchema = z.object({
  nickname: z
    .string()
    .trim()
    .min(1, '닉네임을 적어 주세요')
    .max(NICKNAME_MAX_LENGTH, `닉네임은 ${NICKNAME_MAX_LENGTH}자까지 쓸 수 있어요`),
});

type NicknameForm = z.infer<typeof nicknameSchema>;

/** /nickname 닉네임 정하기: 처음 로그인하면 먼저 여기로 온다. 내 우체통 화면에서 바꾸러 올 수도 있다. */
export function NicknamePage() {
  return <RequireLogin allowWithoutNickname>{(me) => <NicknameContent me={me} />}</RequireLogin>;
}

function NicknameContent({ me }: { me: Me }) {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const nextPath = safeNextPath(searchParams.get('next'));
  const updateNicknameMutation = useUpdateNickname();
  const isFirstTime = me.user.nickname === null;

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<NicknameForm>({
    resolver: zodResolver(nicknameSchema),
    defaultValues: { nickname: me.user.nickname ?? me.user.name },
  });

  const onSubmit = (form: NicknameForm) => {
    updateNicknameMutation.mutate(form.nickname, { onSuccess: () => navigate(nextPath, { replace: true }) });
  };

  return (
    <PageLayout>
      <BrandHeader />
      <h1 className="mb-2 text-2xl leading-[1.3] font-extrabold">
        {isFirstTime ? '닉네임을 정해 주세요' : '닉네임 바꾸기'}
      </h1>
      <p className="mb-6 text-base leading-[1.6] text-cocoa-soft">편지 끝에 보내는 사람 이름으로 찍혀요.</p>

      <form onSubmit={handleSubmit(onSubmit)} noValidate className="flex flex-1 flex-col gap-6">
        <TextField
          id="nickname"
          label="닉네임"
          maxLength={NICKNAME_MAX_LENGTH}
          autoComplete="nickname"
          hint="예: 도윤, 막내"
          error={errors.nickname?.message}
          {...register('nickname')}
        />

        {updateNicknameMutation.isError && (
          <p role="alert" className="rounded-card border-2 border-postbox-red bg-paper p-4 text-base">
            닉네임을 저장하지 못했어요. 다시 시도해 주세요
          </p>
        )}

        <Button type="submit" className="mt-auto" disabled={updateNicknameMutation.isPending}>
          {updateNicknameMutation.isPending ? (
            <>
              <Loader2 size={22} className="animate-spin" aria-hidden />
              저장하는 중이에요
            </>
          ) : (
            '저장하기'
          )}
        </Button>
      </form>
    </PageLayout>
  );
}
