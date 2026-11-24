// 서버는 UTC 시각을 주므로 화면에는 한국 시간으로 바꿔서 보여준다.
const KOREA_TIME_ZONE = 'Asia/Seoul';

const koreanTimeFormat = new Intl.DateTimeFormat('ko-KR', {
  timeZone: KOREA_TIME_ZONE,
  hour: 'numeric',
  minute: '2-digit',
});

const koreanDateFormat = new Intl.DateTimeFormat('ko-KR', {
  timeZone: KOREA_TIME_ZONE,
  month: 'long',
  day: 'numeric',
  weekday: 'short',
});

// 날짜 비교용. en-CA는 "2026-11-24" 모양으로 나온다.
const dateKeyFormat = new Intl.DateTimeFormat('en-CA', { timeZone: KOREA_TIME_ZONE });

/** "오후 3:12" */
export function formatKoreanTime(isoTime: string): string {
  return koreanTimeFormat.format(new Date(isoTime));
}

/** 한국 날짜 기준 "2026-11-24". 같은 날인지 비교할 때 쓴다. */
export function toKoreanDateKey(isoTime: string): string {
  return dateKeyFormat.format(new Date(isoTime));
}

/** "오늘", "어제", 그 밖에는 "11월 22일 (토)" */
export function formatKoreanDateLabel(isoTime: string, now: Date = new Date()): string {
  const dateKey = toKoreanDateKey(isoTime);
  if (dateKey === dateKeyFormat.format(now)) {
    return '오늘';
  }
  const yesterday = new Date(now.getTime() - 24 * 60 * 60 * 1000);
  if (dateKey === dateKeyFormat.format(yesterday)) {
    return '어제';
  }
  return koreanDateFormat.format(new Date(isoTime));
}

/** "오늘 8:10", "어제 8:10", 그 밖에는 "21일 9:30" (오전/오후 없이 짧게) */
export function formatKoreanShortDateTime(isoTime: string, now: Date = new Date()): string {
  const time = formatKoreanTime(isoTime).replace(/^(오전|오후)\s*/, '');
  const label = formatKoreanDateLabel(isoTime, now);
  if (label === '오늘' || label === '어제') {
    return `${label} ${time}`;
  }
  const day = new Intl.DateTimeFormat('ko-KR', { timeZone: KOREA_TIME_ZONE, day: 'numeric' }).format(
    new Date(isoTime),
  );
  return `${day} ${time}`;
}

/** "방금", "5분 전", "2시간 전", "3일 전" */
export function formatRelativeTime(isoTime: string, now: Date = new Date()): string {
  const minutes = Math.floor((now.getTime() - new Date(isoTime).getTime()) / 60_000);
  if (minutes < 1) return '방금';
  if (minutes < 60) return `${minutes}분 전`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours}시간 전`;
  return `${Math.floor(hours / 24)}일 전`;
}
