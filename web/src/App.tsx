import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { BrowserRouter, Route, Routes } from 'react-router-dom';
import { MailQuestion } from 'lucide-react';

import { MessageScreen } from './components/MessageScreen';
import { AdminPage } from './pages/AdminPage';
import { HomePage } from './pages/HomePage';
import { AdminPrinterPage } from './pages/AdminPrinterPage';
import { AdminSoundPage } from './pages/AdminSoundPage';
import { InboxPage } from './pages/InboxPage';
import { JoinCodePage, JoinScanPage } from './pages/JoinPage';
import { LetterStatusPage } from './pages/LetterStatusPage';
import { LoginPage } from './pages/LoginPage';
import { MailboxPage } from './pages/MailboxPage';
import { SoundTestPage } from './pages/SoundTestPage';
import { NicknamePage } from './pages/NicknamePage';
import { PartnerPage } from './pages/PartnerPage';
import { PeoplePage } from './pages/PeoplePage';
import { PickupPage } from './pages/PickupPage';
import { StatusPage } from './pages/StatusPage';
import { WritePage } from './pages/WritePage';

const queryClient = new QueryClient();

function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          {/* 가족 웹: 로그인 → 우체통 등록(QR) → 편지 쓰기 (docs/SPEC.md F0) */}
          <Route path="/" element={<HomePage />} />
          <Route path="/login" element={<LoginPage />} />
          <Route path="/join" element={<JoinScanPage />} />
          <Route path="/join/:code" element={<JoinCodePage />} />
          <Route path="/write/:deviceId" element={<WritePage />} />
          <Route path="/letters/:letterId" element={<LetterStatusPage />} />
          <Route path="/inbox/:deviceId" element={<InboxPage />} />
          <Route path="/nickname" element={<NicknamePage />} />
          <Route path="/people/:deviceId" element={<PeoplePage />} />
          <Route path="/partner/:deviceId" element={<PartnerPage />} />
          <Route path="/status/:deviceId" element={<StatusPage />} />
          {/* 공공장소 우체통 받기 QR: 등록한 사람이 확인하면 인쇄 (docs/SPEC.md F11) */}
          <Route path="/pickup/:code" element={<PickupPage />} />
          {/* 우체통 파이 키오스크 화면 (device/kiosk) */}
          <Route path="/device/:deviceId" element={<MailboxPage />} />
          {/* 스피커 소리 테스트: mp3를 올려 파이 스피커로 튼다 */}
          <Route path="/device/:deviceId/sound-test" element={<SoundTestPage />} />
          {/* 관리자: 우체통 오류 목록 (서버 ADMIN_TOKEN 필요) */}
          <Route path="/admin" element={<AdminPage />} />
          {/* 관리자: 우체통 스피커 소리 테스트 (서버 경유로 파이에서 재생) */}
          <Route path="/admin/sound" element={<AdminSoundPage />} />
          {/* 관리자: 맥 공유 프린터 주소 바꾸기 (서버 경유로 파이가 CUPS 큐를 다시 등록) */}
          <Route path="/admin/printer" element={<AdminPrinterPage />} />
          <Route
            path="*"
            element={
              <MessageScreen
                icon={<MailQuestion size={48} aria-hidden />}
                title="페이지를 찾을 수 없어요"
                description="우체통의 QR 코드를 찍어 주세요"
              />
            }
          />
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  );
}

export default App;
