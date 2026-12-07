import { zodResolver } from '@hookform/resolvers/zod';
import { Link2Off, Loader2, Send } from 'lucide-react';
import { useForm, useWatch } from 'react-hook-form';
import { useNavigate, useParams } from 'react-router-dom';

import { getErrorStatus } from '../api/client';
import type { Me } from '../api/types';
import { BrandHeader } from '../components/BrandHeader';
import { Button } from '../components/Button';
import { DeviceErrorScreen } from '../components/DeviceErrorScreen';
import { FamilyTabs } from '../components/FamilyTabs';
import { MessageScreen } from '../components/MessageScreen';
import { PageLayout } from '../components/PageLayout';
import { RequireLogin } from '../components/RequireLogin';
import { useCreateLetter } from '../hooks/useCreateLetter';
import { useDevice } from '../hooks/useDevice';
import {
  CONTENT_MAX_LENGTH,
  writeLetterSchema,
  type WriteLetterForm,
} from './writeLetterSchema';

export function WritePage() {
  return <RequireLogin>{(me) => <WriteLetter me={me} />}</RequireLogin>;
}

function WriteLetter({ me }: { me: Me }) {
  const { deviceId = '' } = useParams();
  const deviceQuery = useDevice(deviceId);

  if (deviceQuery.isPending) {
    return (
      <MessageScreen
        icon={<Loader2 size={40} className="animate-spin" aria-hidden />}
        title="우체통을 찾고 있어요"
      />
    );
  }

  if (deviceQuery.isError) {
    return <DeviceErrorScreen error={deviceQuery.error} onRetry={() => deviceQuery.refetch()} />;
  }

  // 편지는 내 우체통(QR로 등록한 우체통)의 짝, 곧 상대 우체통으로 간다.
  const pair = deviceQuery.data.pair;
  if (pair === null) {
    return <NoPairScreen deviceId={deviceId} />;
  }

  return (
    <LetterForm
      deviceId={deviceId}
      senderName={me.user.name}
      recipientName={pair.name}
      isRecipientOnline={pair.online}
    />
  );
}

interface LetterFormProps {
  deviceId: string;
  /** 로그인한 구글 계정 이름. 서버도 이 이름으로 보낸다. */
  senderName: string;
  recipientName: string;
  isRecipientOnline: boolean;
}

function LetterForm({ deviceId, senderName, recipientName, isRecipientOnline }: LetterFormProps) {
  const navigate = useNavigate();
  const createLetterMutation = useCreateLetter();
  const {
    register,
    handleSubmit,
    control,
    formState: { errors },
  } = useForm<WriteLetterForm>({
    resolver: zodResolver(writeLetterSchema),
    defaultValues: { content: '' },
  });

  const contentLength = useWatch({ control, name: 'content' }).length;
  const isSending = createLetterMutation.isPending;

  const onSubmit = (form: WriteLetterForm) => {
    createLetterMutation.mutate(
      { deviceId, request: { content: form.content } },
      { onSuccess: (letter) => navigate(`/letters/${letter.id}`) },
    );
  };

  return (
    <PageLayout>
      <BrandHeader />
      <FamilyTabs deviceId={deviceId} />

      <section aria-label="받는 우체통" className="mb-6 rounded-card bg-pink-soft px-5 py-4">
        <p className="text-[13px] leading-[1.4] text-cocoa-soft">받는 우체통</p>
        <div className="mt-1 flex flex-wrap items-center gap-2">
          <h1 className="text-2xl leading-[1.3] font-extrabold">{recipientName}</h1>
          <ConnectionBadge isOnline={isRecipientOnline} />
        </div>
      </section>

      <form onSubmit={handleSubmit(onSubmit)} noValidate className="flex flex-1 flex-col gap-5">
        {/* 피그마 "01 편지 쓰기": 보내는 사람은 로그인한 이름으로 채워지고 고칠 수 없다. */}
        <div className="flex flex-col gap-2">
          <p id="sender_label" className="text-base leading-[1.4] font-extrabold">
            보내는 사람
          </p>
          <p
            aria-labelledby="sender_label"
            className="flex min-h-13 items-center rounded-field bg-kraft/70 px-4 text-base"
          >
            {senderName}
          </p>
          <p className="text-[13px] text-cocoa-soft">로그인한 이름으로 자동 입력돼요</p>
        </div>

        <div className="flex flex-1 flex-col gap-2">
          <div className="flex items-end justify-between">
            <label htmlFor="content" className="text-base leading-[1.4] font-extrabold">
              편지
            </label>
            <span
              className={`text-[13px] leading-[1.4] ${contentLength > CONTENT_MAX_LENGTH ? 'text-postbox-red' : 'text-cocoa-soft'}`}
              aria-live="polite"
            >
              {contentLength} / {CONTENT_MAX_LENGTH}
            </span>
          </div>
          {/* 편지지처럼 흰 종이에 옅은 줄을 깐다. 줄 간격은 글자 줄 높이(32px)와 맞춘다. */}
          <textarea
            id="content"
            rows={8}
            maxLength={CONTENT_MAX_LENGTH}
            placeholder="하고 싶은 말을 적어 주세요"
            aria-invalid={errors.content ? 'true' : 'false'}
            aria-describedby={errors.content ? 'content_error' : undefined}
            className="min-h-64 flex-1 resize-none rounded-field border-2 border-kraft bg-paper bg-[linear-gradient(to_bottom,transparent_31px,var(--color-kraft)_31px)] bg-size-[100%_32px] bg-local px-4 py-[6px] text-lg leading-8 outline-none placeholder:text-cocoa-soft focus:border-letter-pink"
            {...register('content')}
          />
          {errors.content && (
            <p id="content_error" role="alert" className="text-sm text-postbox-red">
              {errors.content.message}
            </p>
          )}
        </div>

        {createLetterMutation.isError && (
          <p role="alert" className="rounded-card border-2 border-postbox-red bg-paper p-4 text-base">
            {getErrorStatus(createLetterMutation.error) === 409
              ? '연결된 상대 우체통이 없어서 보내지 못했어요'
              : '편지를 보내지 못했어요. 다시 시도해 주세요'}
          </p>
        )}

        <Button type="submit" disabled={isSending}>
          {isSending ? (
            <>
              <Loader2 size={22} className="animate-spin" aria-hidden />
              보내는 중이에요
            </>
          ) : (
            <>
              <Send size={22} aria-hidden />
              편지 보내기
            </>
          )}
        </Button>
      </form>
    </PageLayout>
  );
}

/** 내 우체통에 짝(상대 우체통)이 아직 없을 때 */
function NoPairScreen({ deviceId }: { deviceId: string }) {
  return (
    <PageLayout>
      <BrandHeader />
      <FamilyTabs deviceId={deviceId} />
      <div className="flex flex-1 flex-col items-center justify-center gap-3 py-12 text-center">
        <Link2Off size={48} className="text-letter-pink" aria-hidden />
        <h1 className="text-xl font-extrabold">아직 상대 우체통이 연결되지 않았어요</h1>
        <p className="text-base leading-[1.6] text-cocoa-soft">상대 우체통이 연결되면 편지를 보낼 수 있어요</p>
      </div>
    </PageLayout>
  );
}

/** 받는 우체통 연결 상태 배지 (피그마: 흰 알약 + 세이지 점) */
function ConnectionBadge({ isOnline }: { isOnline: boolean }) {
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full bg-paper px-2.5 py-1 text-[13px] leading-none font-bold">
      <span
        aria-hidden
        className={`size-2 rounded-full ${isOnline ? 'bg-sage' : 'bg-kraft'}`}
      />
      {isOnline ? '연결됨' : '연결 안 됨'}
    </span>
  );
}
