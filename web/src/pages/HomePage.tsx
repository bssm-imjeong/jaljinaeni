import { Navigate } from 'react-router-dom';

import { RequireLogin } from '../components/RequireLogin';

/** / 첫 화면: 등록한 우체통이 없으면 등록 화면, 있으면 처음 등록한 우체통의 편지 쓰기로 간다. */
export function HomePage() {
  return (
    <RequireLogin>
      {(me) =>
        me.devices.length === 0 ? (
          <Navigate to="/join" replace />
        ) : (
          <Navigate to={`/write/${encodeURIComponent(me.devices[0].id)}`} replace />
        )
      }
    </RequireLogin>
  );
}
