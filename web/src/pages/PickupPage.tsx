import { useMutation, useQuery } from '@tanstack/react-query';
import { CheckCircle2, Loader2, MailQuestion, Printer, ShieldX, TimerOff, WifiOff } from 'lucide-react';
import { useParams } from 'react-router-dom';

import { getErrorStatus, retryUnlessClientError } from '../api/client';
import { confirmPickup, fetchPickup, type PickupInfo } from '../api/pickup';
import { BrandHeader } from '../components/BrandHeader';
import { Button } from '../components/Button';
import { MessageScreen } from '../components/MessageScreen';
import { PageLayout } from '../components/PageLayout';
import { RequireLogin } from '../components/RequireLogin';

/**
 * /pickup/:code 공공장소 우체통의 받기 QR로 열리는 주소 (docs/SPEC.md F11)
 * 로그인한 사람이 그 우체통에 등록한 사람이면 [인쇄하기]로 기다리는 편지를 인쇄한다.
 * 편지 내용은 여기서도 보여주지 않는다. 종이로만 받는다.
 */
export function PickupPage() {
  return <RequireLogin>{() => <PickupContent />}</RequireLogin>;
}

const EXPIRED_MESSAGE = 'QR이 만료됐어요. 우체통에서 [편지 받기]를 다시 눌러 주세요';

function PickupContent() {
  const { code = '' } = useParams();
  const pickupQuery = useQuery({
    queryKey: ['pickup', code],
    queryFn: () => fetchPickup(code),
    retry: (failureCount, error) => getErrorStatus(error) !== 410 && retryUnlessClientError(failureCount, error),
    // 코드는 한 번만 쓰이므로 다시 묻지 않는다.
    refetchOnWindowFocus: false,
  });
  const confirmMutation = useMutation({ mutationFn: () => confirmPickup(code) });

  if (confirmMutation.isSuccess) {
    return (
      <MessageScreen
        icon={<CheckCircle2 size={56} className="fill-sage text-paper" aria-hidden />}
        title={`편지 ${confirmMutation.data}통을 인쇄해요`}
        description="우체통에서 종이를 꺼내 주세요"
      />
    );
  }

  if (pickupQuery.isPending) {
    return <MessageScreen icon={<Loader2 size={40} className="animate-spin" aria-hidden />} title="확인하고 있어요" />;
  }

  if (pickupQuery.isError) {
    if (getErrorStatus(pickupQuery.error) === 410) {
      return <MessageScreen icon={<TimerOff size={48} aria-hidden />} title="QR이 만료됐어요" description={EXPIRED_MESSAGE} />;
    }
    return (
      <MessageScreen
        icon={<WifiOff size={48} aria-hidden />}
        title="확인하지 못했어요"
        description="잠시 뒤 다시 시도해 주세요"
        action={<Button onClick={() => pickupQuery.refetch()}>다시 시도하기</Button>}
      />
    );
  }

  return (
    <PickupConfirm
      pickup={pickupQuery.data}
      isPrinting={confirmMutation.isPending}
      errorStatus={confirmMutation.isError ? (getErrorStatus(confirmMutation.error) ?? 0) : null}
      onConfirm={() => confirmMutation.mutate()}
    />
  );
}

interface PickupConfirmProps {
  pickup: PickupInfo;
  isPrinting: boolean;
  /** 인쇄 요청이 실패한 상태 코드. 네트워크 오류면 0, 실패하지 않았으면 null */
  errorStatus: number | null;
  onConfirm: () => void;
}

function PickupConfirm({ pickup, isPrinting, errorStatus, onConfirm }: PickupConfirmProps) {
  if (!pickup.is_member || errorStatus === 403) {
    return (
      <MessageScreen
        icon={<ShieldX size={48} aria-hidden />}
        title="이 우체통에 등록한 사람만 받을 수 있어요"
        description={`${pickup.device_name}에 등록한 계정으로 로그인해 주세요`}
      />
    );
  }
  if (errorStatus === 410) {
    return <MessageScreen icon={<TimerOff size={48} aria-hidden />} title="QR이 만료됐어요" description={EXPIRED_MESSAGE} />;
  }
  if (pickup.waiting_count === 0) {
    return <MessageScreen icon={<MailQuestion size={48} aria-hidden />} title="기다리는 편지가 없어요" />;
  }

  return (
    <PageLayout>
      <BrandHeader />
      <div className="flex flex-1 flex-col items-center justify-center">
        <section className="w-full rounded-card border-2 border-kraft bg-paper px-6 py-8 text-center">
          <Printer size={56} className="mx-auto text-letter-pink" aria-hidden />
          <h1 className="mt-4 text-2xl leading-[1.3] font-extrabold">{pickup.device_name}</h1>
          <p className="mt-2 text-lg leading-[1.6]">편지 {pickup.waiting_count}통을 인쇄할까요?</p>
          <p className="mt-1 text-base text-cocoa-soft">우체통에서 종이로 나와요</p>
        </section>
        {errorStatus !== null && (
          <p role="alert" className="mt-4 text-center text-base text-postbox-red">
            {errorStatus === 409 ? '우체통이 꺼져 있어요' : '인쇄하지 못했어요. 다시 눌러 주세요'}
          </p>
        )}
        <Button className="mt-6" disabled={isPrinting} onClick={onConfirm}>
          {isPrinting ? <Loader2 size={22} className="animate-spin" aria-hidden /> : null}
          인쇄하기
        </Button>
      </div>
    </PageLayout>
  );
}
