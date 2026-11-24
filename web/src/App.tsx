import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { BrowserRouter, Route, Routes } from 'react-router-dom';
import { MailQuestion } from 'lucide-react';

import { MessageScreen } from './components/MessageScreen';
import { InboxPage } from './pages/InboxPage';
import { LetterStatusPage } from './pages/LetterStatusPage';
import { WritePage } from './pages/WritePage';

const queryClient = new QueryClient();

function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          <Route path="/write/:deviceId" element={<WritePage />} />
          <Route path="/letters/:letterId" element={<LetterStatusPage />} />
          <Route path="/inbox/:deviceId" element={<InboxPage />} />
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
