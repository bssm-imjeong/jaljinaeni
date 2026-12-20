import { zodResolver } from '@hookform/resolvers/zod';
import { Link2Off, Loader2, Send, UserPlus } from 'lucide-react';
import { useState } from 'react';
import { useForm, useWatch } from 'react-hook-form';
import { Link, useNavigate, useParams } from 'react-router-dom';

import { getErrorStatus } from '../api/client';
import type { Me, Relationship } from '../api/types';
import { BrandHeader } from '../components/BrandHeader';
import { Button } from '../components/Button';
import { DeviceErrorScreen } from '../components/DeviceErrorScreen';
import { FamilyTabs } from '../components/FamilyTabs';
import { MessageScreen } from '../components/MessageScreen';
import { PageLayout } from '../components/PageLayout';
import { RequireLogin } from '../components/RequireLogin';
import { useCreateLetter } from '../hooks/useCreateLetter';
import { useDevice } from '../hooks/useDevice';
import { useRelationships } from '../hooks/useRelationships';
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
  const relationshipsQuery = useRelationships(deviceId);

  if (deviceQuery.isPending || relationshipsQuery.isPending) {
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
  if (relationshipsQuery.isError) {
    return <DeviceErrorScreen error={relationshipsQuery.error} onRetry={() => relationshipsQuery.refetch()} />;
  }

  // 편지는 보통 내 우체통의 짝으로 간다. 서버가 시연 모드면 QR을 찍은 내 우체통으로 간다.
  const destination = deviceQuery.data.letter_destination;
  if (destination === null) {
    return <NoPairScreen deviceId={deviceId} />;
  }

  return (
    <LetterForm
      deviceId={deviceId}
      senderName={me.user.nickname ?? me.user.name}
      mailboxName={destination.name}
      isMailboxOnline={destination.online}
      relationships={relationshipsQuery.data}
    />
  );
}

interface LetterFormProps {
  deviceId: string;
  /** 내 닉네임. 서버도 이 이름으로 보낸다. */
  senderName: string;
  /** 편지가 인쇄되는 우체통 */
  mailboxName: string;
  isMailboxOnline: boolean;
  /** 받는 사람 후보. 비어 있으면 호칭 없이 보낸다. */
  relationships: Relationship[];
}

function LetterForm({ deviceId, senderName, mailboxName, isMailboxOnline, relationships }: LetterFormProps) {
  const navigate = useNavigate();
  // 받는 사람은 처음엔 첫 번째 사람으로 골라 둔다. 정한 사람이 있으면 늘 한 명이 골라져 있다.
  const [recipientId, setRecipientId] = useState<number | null>(relationships[0]?.id ?? null);
  const recipient = relationships.find((relationship) => relationship.id === recipientId) ?? null;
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
      { deviceId, request: { content: form.content, relationship_id: recipient?.id } },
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
          <h1 className="text-2xl leading-[1.3] font-extrabold">{mailboxName}</h1>
          <ConnectionBadge isOnline={isMailboxOnline} />
        </div>
      </section>

      <RecipientPicker
        deviceId={deviceId}
        relationships={relationships}
        selectedId={recipientId}
        onSelect={setRecipientId}
      />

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
            {recipient ? `${recipient.title_for_me} ${senderName}` : senderName}
          </p>
          <p className="text-[13px] text-cocoa-soft">
            {recipient
              ? `편지 끝에 "${recipient.title_for_me} ${senderName} 드림"으로 찍혀요`
              : '내 닉네임으로 자동 입력돼요'}
          </p>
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

interface RecipientPickerProps {
  deviceId: string;
  relationships: Relationship[];
  selectedId: number | null;
  onSelect: (id: number) => void;
}

/** 받는 사람 고르기. 정한 사람이 없으면 사람을 추가하러 가는 길을 보여준다. */
function RecipientPicker({ deviceId, relationships, selectedId, onSelect }: RecipientPickerProps) {
  const peoplePath = `/people/${encodeURIComponent(deviceId)}`;

  return (
    <fieldset className="mb-6 flex flex-col gap-2">
      <legend className="mb-2 text-base leading-[1.4] font-extrabold">받는 사람</legend>
      {relationships.length === 0 ? (
        <p className="text-[15px] leading-[1.6] text-cocoa-soft">
          받는 사람을 정하면 편지에 &ldquo;할아버지께&rdquo;처럼 호칭이 찍혀요.{' '}
          <Link to={peoplePath} className="font-bold text-cocoa underline underline-offset-4">
            사람 추가하기
          </Link>
        </p>
      ) : (
        <div className="flex flex-wrap gap-2">
          {relationships.map((relationship) => {
            const isSelected = relationship.id === selectedId;
            return (
              <label
                key={relationship.id}
                className={`flex min-h-12 cursor-pointer items-center rounded-full border-2 px-4 text-base font-bold has-focus-visible:outline-3 has-focus-visible:outline-letter-pink ${
                  isSelected ? 'border-cocoa bg-cocoa text-paper' : 'border-kraft bg-paper text-cocoa'
                }`}
              >
                <input
                  type="radio"
                  name="recipient"
                  value={relationship.id}
                  checked={isSelected}
                  onChange={() => onSelect(relationship.id)}
                  className="sr-only"
                />
                {relationship.title_for_them}께
              </label>
            );
          })}
          <Link
            to={peoplePath}
            aria-label="받는 사람 추가하기"
            className="flex min-h-12 items-center gap-1 rounded-full border-2 border-dashed border-kraft px-4 text-base font-bold text-cocoa-soft"
          >
            <UserPlus size={18} aria-hidden />
            추가
          </Link>
        </div>
      )}
    </fieldset>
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
