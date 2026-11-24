import { zodResolver } from '@hookform/resolvers/zod';
import { Inbox, Loader2, MailQuestion, Send, WifiOff } from 'lucide-react';
import { useForm, useWatch } from 'react-hook-form';
import { Link, useNavigate, useParams } from 'react-router-dom';

import { getErrorStatus } from '../api/client';
import { BrandHeader } from '../components/BrandHeader';
import { Button } from '../components/Button';
import { MessageScreen } from '../components/MessageScreen';
import { PageLayout } from '../components/PageLayout';
import { useCreateLetter } from '../hooks/useCreateLetter';
import { useDevice } from '../hooks/useDevice';
import { loadSenderName, saveSenderName } from '../lib/senderNameStorage';
import {
  CONTENT_MAX_LENGTH,
  SENDER_NAME_MAX_LENGTH,
  writeLetterSchema,
  type WriteLetterForm,
} from './writeLetterSchema';

export function WritePage() {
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
    if (getErrorStatus(deviceQuery.error) === 404) {
      return (
        <MessageScreen
          icon={<MailQuestion size={48} aria-hidden />}
          title="우체통을 찾을 수 없어요"
          description="QR 코드를 다시 찍어 주세요"
        />
      );
    }
    return (
      <MessageScreen
        icon={<WifiOff size={48} aria-hidden />}
        title="우체통 정보를 불러오지 못했어요"
        description="잠시 뒤 다시 시도해 주세요"
        action={<Button onClick={() => deviceQuery.refetch()}>다시 시도하기</Button>}
      />
    );
  }

  const recipientName = deviceQuery.data.pair?.name;
  if (!recipientName) {
    return (
      <MessageScreen
        icon={<MailQuestion size={48} aria-hidden />}
        title="편지를 받을 우체통이 없어요"
        description="이 우체통과 연결된 짝 우체통이 아직 없어요"
      />
    );
  }

  return (
    <LetterForm
      deviceId={deviceId}
      recipientName={recipientName}
      isRecipientOnline={deviceQuery.data.pair?.online ?? false}
    />
  );
}

interface LetterFormProps {
  deviceId: string;
  recipientName: string;
  isRecipientOnline: boolean;
}

function LetterForm({ deviceId, recipientName, isRecipientOnline }: LetterFormProps) {
  const navigate = useNavigate();
  const createLetterMutation = useCreateLetter();
  const {
    register,
    handleSubmit,
    control,
    formState: { errors },
  } = useForm<WriteLetterForm>({
    resolver: zodResolver(writeLetterSchema),
    defaultValues: { sender_name: loadSenderName(), content: '' },
  });

  const contentLength = useWatch({ control, name: 'content' }).length;
  const isSending = createLetterMutation.isPending;

  const onSubmit = (form: WriteLetterForm) => {
    createLetterMutation.mutate(
      { deviceId, request: { sender_name: form.sender_name, content: form.content } },
      {
        onSuccess: (letter) => {
          saveSenderName(form.sender_name);
          navigate(`/letters/${letter.id}`);
        },
      },
    );
  };

  return (
    <PageLayout>
      <BrandHeader
        action={
          <Link
            to={`/inbox/${encodeURIComponent(deviceId)}`}
            className="inline-flex min-h-12 items-center gap-1.5 rounded-card px-3 text-base font-extrabold text-cocoa focus-visible:outline-3 focus-visible:outline-letter-pink"
          >
            <Inbox size={22} aria-hidden />
            편지함
          </Link>
        }
      />

      <section aria-label="받는 우체통" className="mb-6 rounded-card bg-pink-soft px-5 py-4">
        <p className="text-[13px] leading-[1.4] text-cocoa-soft">받는 우체통</p>
        <div className="mt-1 flex flex-wrap items-center gap-2">
          <h1 className="text-2xl leading-[1.3] font-extrabold">{recipientName}</h1>
          <ConnectionBadge isOnline={isRecipientOnline} />
        </div>
      </section>

      <form onSubmit={handleSubmit(onSubmit)} noValidate className="flex flex-1 flex-col gap-5">
        <div className="flex flex-col gap-2">
          <label htmlFor="sender_name" className="text-base leading-[1.4] font-extrabold">
            보내는 사람
          </label>
          <input
            id="sender_name"
            type="text"
            autoComplete="name"
            maxLength={SENDER_NAME_MAX_LENGTH}
            placeholder="예: 도윤"
            aria-invalid={errors.sender_name ? 'true' : 'false'}
            aria-describedby={errors.sender_name ? 'sender_name_error' : undefined}
            className="min-h-13 rounded-field border-2 border-transparent bg-field px-4 text-base outline-none placeholder:text-cocoa-soft focus:border-letter-pink"
            {...register('sender_name')}
          />
          {errors.sender_name && (
            <p id="sender_name_error" role="alert" className="text-sm text-postbox-red">
              {errors.sender_name.message}
            </p>
          )}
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
            편지를 보내지 못했어요. 다시 시도해 주세요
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

/** 짝 우체통 연결 상태 배지 (피그마: 흰 알약 + 세이지 점) */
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
