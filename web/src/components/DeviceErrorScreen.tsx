import { Lock, MailQuestion, WifiOff } from 'lucide-react';
import { useNavigate } from 'react-router-dom';

import { getErrorStatus } from '../api/client';
import { Button } from './Button';
import { MessageScreen } from './MessageScreen';

interface DeviceErrorScreenProps {
  error: unknown;
  onRetry: () => void;
}

/** 우체통 정보를 못 불러왔을 때: 없는 우체통(404), 등록하지 않은 우체통(403), 그 밖의 오류 */
export function DeviceErrorScreen({ error, onRetry }: DeviceErrorScreenProps) {
  const navigate = useNavigate();
  const status = getErrorStatus(error);

  if (status === 404) {
    return (
      <MessageScreen
        icon={<MailQuestion size={48} aria-hidden />}
        title="우체통을 찾을 수 없어요"
        description="우체통의 QR 코드를 다시 찍어 주세요"
        action={<Button onClick={() => navigate('/join')}>QR 찍기</Button>}
      />
    );
  }
  if (status === 403) {
    return (
      <MessageScreen
        icon={<Lock size={48} aria-hidden />}
        title="아직 연결하지 않은 우체통이에요"
        description="우체통에 붙은 QR을 찍으면 편지를 보낼 수 있어요"
        action={<Button onClick={() => navigate('/join')}>QR 찍고 연결하기</Button>}
      />
    );
  }
  return (
    <MessageScreen
      icon={<WifiOff size={48} aria-hidden />}
      title="우체통 정보를 불러오지 못했어요"
      description="잠시 뒤 다시 시도해 주세요"
      action={<Button onClick={onRetry}>다시 시도하기</Button>}
    />
  );
}
