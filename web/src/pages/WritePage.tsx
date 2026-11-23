import { zodResolver } from '@hookform/resolvers/zod';
import { Loader2, MailQuestion, Send, WifiOff } from 'lucide-react';
import { useForm, useWatch } from 'react-hook-form';
import { useNavigate, useParams } from 'react-router-dom';

import { getErrorStatus } from '../api/client';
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

  return <LetterForm deviceId={deviceId} recipientName={recipientName} />;
}

interface LetterFormProps {
  deviceId: string;
  recipientName: string;
}

function LetterForm({ deviceId, recipientName }: LetterFormProps) {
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
      { from_device: deviceId, sender_name: form.sender_name, content: form.content },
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
      <header className="mb-6">
        <p className="text-[13px] leading-[1.4] text-cocoa-soft">받는 우체통</p>
        <h1 className="font-display text-[28px] leading-[1.3]">{recipientName}</h1>
      </header>

      <form onSubmit={handleSubmit(onSubmit)} noValidate className="flex flex-1 flex-col gap-5">
        <div className="flex flex-col gap-2">
          <label htmlFor="sender_name" className="font-display text-xl leading-[1.4]">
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
            className="min-h-14 rounded-card border-2 border-paper-line bg-paper px-4 text-base outline-none focus:border-letter-pink"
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
            <label htmlFor="content" className="font-display text-xl leading-[1.4]">
              편지
            </label>
            <span
              className={`text-[13px] leading-[1.4] ${contentLength > CONTENT_MAX_LENGTH ? 'text-postbox-red' : 'text-cocoa-soft'}`}
              aria-live="polite"
            >
              {contentLength} / {CONTENT_MAX_LENGTH}
            </span>
          </div>
          {/* 편지지처럼 흰 종이에 옅은 줄을 깐다. 줄 간격은 본문 줄 높이(16px × 2)와 맞춘다. */}
          <textarea
            id="content"
            rows={10}
            maxLength={CONTENT_MAX_LENGTH}
            placeholder="하고 싶은 말을 적어 주세요"
            aria-invalid={errors.content ? 'true' : 'false'}
            aria-describedby={errors.content ? 'content_error' : undefined}
            className="min-h-80 flex-1 resize-none rounded-card border-2 border-paper-line bg-paper bg-[linear-gradient(to_bottom,transparent_31px,var(--color-paper-line)_31px)] bg-size-[100%_32px] bg-local px-4 py-[6px] text-lg leading-8 outline-none focus:border-letter-pink"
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
