import { zodResolver } from '@hookform/resolvers/zod';
import { Loader2, Pencil, Plus, Trash2, Users } from 'lucide-react';
import { useState, type ReactNode } from 'react';
import { useForm } from 'react-hook-form';
import { useParams } from 'react-router-dom';

import { getErrorStatus } from '../api/client';
import type { Relationship, RelationshipRequest } from '../api/types';
import { BrandHeader } from '../components/BrandHeader';
import { Button } from '../components/Button';
import { DeviceErrorScreen } from '../components/DeviceErrorScreen';
import { FamilyTabs } from '../components/FamilyTabs';
import { MessageScreen } from '../components/MessageScreen';
import { PageLayout } from '../components/PageLayout';
import { RequireLogin } from '../components/RequireLogin';
import { TextField } from '../components/TextField';
import { useDevice } from '../hooks/useDevice';
import {
  useCreateRelationship,
  useDeleteRelationship,
  useRelationships,
  useUpdateRelationship,
} from '../hooks/useRelationships';
import {
  relationshipSchema,
  TITLE_FOR_ME_SUGGESTIONS,
  TITLE_FOR_THEM_SUGGESTIONS,
  TITLE_MAX_LENGTH,
  type RelationshipForm,
} from './relationshipSchema';

/** /people/:deviceId 편지 주고받는 사람: 상대를 부르는 호칭과 상대가 나를 부르는 호칭을 정한다. */
export function PeoplePage() {
  return <RequireLogin>{() => <PeopleContent />}</RequireLogin>;
}

function PeopleContent() {
  const { deviceId = '' } = useParams();
  const relationshipsQuery = useRelationships(deviceId);
  // 상대 우체통 이름은 설명에만 쓴다. 못 불러와도 목록은 보여준다.
  const deviceQuery = useDevice(deviceId);
  const [editing, setEditing] = useState<Relationship | 'new' | null>(null);

  if (relationshipsQuery.isPending) {
    return (
      <MessageScreen icon={<Loader2 size={40} className="animate-spin" aria-hidden />} title="잠시만요" />
    );
  }

  if (relationshipsQuery.isError) {
    return <DeviceErrorScreen error={relationshipsQuery.error} onRetry={() => relationshipsQuery.refetch()} />;
  }

  const relationships = relationshipsQuery.data;
  const pairName = deviceQuery.data?.pair?.name;

  return (
    <PageLayout>
      <BrandHeader />
      <FamilyTabs deviceId={deviceId} />

      <h1 className="mb-2 text-2xl leading-[1.3] font-extrabold">편지 주고받는 사람</h1>
      <p className="mb-6 text-base leading-[1.6] text-cocoa-soft">
        {pairName ? `${pairName}에 있는 사람을 ` : '상대를 '}어떻게 부르는지 정해요. 편지에 "할아버지께",
        "손자 도윤 드림"처럼 찍혀요.
      </p>

      {relationships.length === 0 && editing === null && (
        <div className="flex flex-col items-center gap-3 py-8 text-center">
          <Users size={48} className="text-letter-pink" aria-hidden />
          <p className="text-lg font-extrabold">아직 정한 사람이 없어요</p>
        </div>
      )}

      <ul className="mb-6 flex flex-col gap-3">
        {relationships.map((relationship) =>
          editing !== 'new' && editing?.id === relationship.id ? (
            <li key={relationship.id}>
              <RelationshipEditor deviceId={deviceId} editing={relationship} onDone={() => setEditing(null)} />
            </li>
          ) : (
            <li key={relationship.id}>
              <RelationshipCard
                deviceId={deviceId}
                relationship={relationship}
                onEdit={() => setEditing(relationship)}
              />
            </li>
          ),
        )}
      </ul>

      {editing === 'new' ? (
        <RelationshipEditor deviceId={deviceId} editing={null} onDone={() => setEditing(null)} />
      ) : (
        <Button variant="secondary" onClick={() => setEditing('new')}>
          <Plus size={22} aria-hidden />
          사람 추가하기
        </Button>
      )}
    </PageLayout>
  );
}

interface RelationshipCardProps {
  deviceId: string;
  relationship: Relationship;
  onEdit: () => void;
}

function RelationshipCard({ deviceId, relationship, onEdit }: RelationshipCardProps) {
  const deleteMutation = useDeleteRelationship(deviceId);
  const [isConfirmingDelete, setIsConfirmingDelete] = useState(false);

  return (
    <article className="rounded-card border-2 border-kraft bg-paper p-4">
      <div className="flex items-center gap-3">
        <span
          aria-hidden
          className="flex size-12 shrink-0 items-center justify-center rounded-full bg-pink-soft font-display text-xl"
        >
          {relationship.title_for_them.at(0)}
        </span>
        <div className="min-w-0 flex-1">
          <h2 className="text-xl leading-[1.3] font-extrabold">{relationship.title_for_them}</h2>
          <p className="text-[15px] text-cocoa-soft">나를 &lsquo;{relationship.title_for_me}&rsquo;(이)라고 불러요</p>
        </div>
      </div>

      {isConfirmingDelete ? (
        <div className="mt-4 flex flex-col gap-2">
          <p className="text-base font-bold">{relationship.title_for_them}을(를) 목록에서 지울까요? 보낸 편지는 남아요.</p>
          <div className="flex gap-2">
            <Button
              className="flex-1"
              disabled={deleteMutation.isPending}
              onClick={() => deleteMutation.mutate(relationship.id)}
            >
              지우기
            </Button>
            <Button variant="secondary" className="flex-1" onClick={() => setIsConfirmingDelete(false)}>
              그대로 두기
            </Button>
          </div>
          {deleteMutation.isError && (
            <p role="alert" className="text-sm text-postbox-red">
              지우지 못했어요. 다시 시도해 주세요
            </p>
          )}
        </div>
      ) : (
        <div className="mt-4 flex gap-2">
          <SmallButton onClick={onEdit} label={`${relationship.title_for_them} 호칭 고치기`}>
            <Pencil size={18} aria-hidden />
            고치기
          </SmallButton>
          <SmallButton onClick={() => setIsConfirmingDelete(true)} label={`${relationship.title_for_them} 지우기`}>
            <Trash2 size={18} aria-hidden />
            지우기
          </SmallButton>
        </div>
      )}
    </article>
  );
}

function SmallButton({ onClick, label, children }: { onClick: () => void; label: string; children: ReactNode }) {
  return (
    <button
      type="button"
      aria-label={label}
      onClick={onClick}
      className="flex min-h-11 flex-1 items-center justify-center gap-1.5 rounded-full border-2 border-kraft bg-paper text-[15px] font-bold text-cocoa focus-visible:outline-3 focus-visible:outline-letter-pink"
    >
      {children}
    </button>
  );
}

interface RelationshipEditorProps {
  deviceId: string;
  /** 고칠 관계. 새로 만들면 null */
  editing: Relationship | null;
  onDone: () => void;
}

/** 호칭 두 개를 정하는 폼. 자주 쓰는 호칭은 눌러서 바로 넣을 수 있다. */
function RelationshipEditor({ deviceId, editing, onDone }: RelationshipEditorProps) {
  const createMutation = useCreateRelationship(deviceId);
  const updateMutation = useUpdateRelationship(deviceId);
  const mutation = editing ? updateMutation : createMutation;
  const {
    register,
    handleSubmit,
    setValue,
    formState: { errors },
  } = useForm<RelationshipForm>({
    resolver: zodResolver(relationshipSchema),
    defaultValues: {
      title_for_them: editing?.title_for_them ?? '',
      title_for_me: editing?.title_for_me ?? '',
    },
  });

  const onSubmit = (form: RelationshipForm) => {
    const request: RelationshipRequest = form;
    if (editing) {
      updateMutation.mutate({ id: editing.id, request }, { onSuccess: onDone });
    } else {
      createMutation.mutate(request, { onSuccess: onDone });
    }
  };

  const pickTitle = (field: keyof RelationshipForm, title: string) =>
    setValue(field, title, { shouldValidate: true, shouldDirty: true });

  return (
    <form
      onSubmit={handleSubmit(onSubmit)}
      noValidate
      aria-label={editing ? '호칭 고치기' : '사람 추가하기'}
      className="flex flex-col gap-5 rounded-card border-2 border-letter-pink bg-paper p-4"
    >
      <div className="flex flex-col gap-2">
        <TextField
          id="title_for_them"
          label="내가 상대를 부르는 호칭"
          placeholder="할아버지"
          maxLength={TITLE_MAX_LENGTH}
          error={errors.title_for_them?.message}
          {...register('title_for_them')}
        />
        <TitleSuggestions titles={TITLE_FOR_THEM_SUGGESTIONS} onPick={(title) => pickTitle('title_for_them', title)} />
      </div>

      <div className="flex flex-col gap-2">
        <TextField
          id="title_for_me"
          label="상대가 나를 부르는 호칭"
          placeholder="손자"
          maxLength={TITLE_MAX_LENGTH}
          error={errors.title_for_me?.message}
          {...register('title_for_me')}
        />
        <TitleSuggestions titles={TITLE_FOR_ME_SUGGESTIONS} onPick={(title) => pickTitle('title_for_me', title)} />
      </div>

      {mutation.isError && (
        <p role="alert" className="text-base text-postbox-red">
          {getErrorStatus(mutation.error) === 409
            ? '같은 호칭으로 부르는 사람이 이미 있어요'
            : '저장하지 못했어요. 다시 시도해 주세요'}
        </p>
      )}

      <div className="flex gap-2">
        <Button type="submit" className="flex-1" disabled={mutation.isPending}>
          {mutation.isPending ? <Loader2 size={22} className="animate-spin" aria-hidden /> : '저장하기'}
        </Button>
        <Button variant="secondary" className="flex-1" onClick={onDone}>
          취소
        </Button>
      </div>
    </form>
  );
}

function TitleSuggestions({ titles, onPick }: { titles: string[]; onPick: (title: string) => void }) {
  return (
    <div className="flex flex-wrap gap-2">
      {titles.map((title) => (
        <button
          key={title}
          type="button"
          onClick={() => onPick(title)}
          className="min-h-10 rounded-full bg-kraft/60 px-3.5 text-[15px] font-bold text-cocoa focus-visible:outline-3 focus-visible:outline-letter-pink"
        >
          {title}
        </button>
      ))}
    </div>
  );
}
