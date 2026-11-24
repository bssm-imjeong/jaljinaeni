import { NavLink } from 'react-router-dom';

const TABS = [
  { label: '편지 쓰기', path: 'write' },
  { label: '편지함', path: 'inbox' },
  { label: '안부', path: 'status' },
];

/** 가족 웹 위쪽 탭: 편지 쓰기 / 편지함 / 안부 (피그마 가족 웹 01, 03, 04) */
export function FamilyTabs({ deviceId }: { deviceId: string }) {
  return (
    <nav aria-label="가족 웹 메뉴" className="mb-6 flex rounded-full bg-kraft p-1">
      {TABS.map((tab) => (
        <NavLink
          key={tab.path}
          to={`/${tab.path}/${encodeURIComponent(deviceId)}`}
          className={({ isActive }) =>
            `flex min-h-11 flex-1 items-center justify-center rounded-full text-base transition-colors focus-visible:outline-3 focus-visible:outline-letter-pink ${
              isActive ? 'bg-paper font-extrabold text-cocoa shadow-sm' : 'text-cocoa-soft'
            }`
          }
        >
          {tab.label}
        </NavLink>
      ))}
    </nav>
  );
}
