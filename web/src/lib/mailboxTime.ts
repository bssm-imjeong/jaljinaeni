// 우체통 화면(MailboxPage)용 한국 시간 표시. 가족 웹의 lib/koreanTime.ts(편지함)와 합칠 수 있다.
const TIME_ZONE = 'Asia/Seoul';

const dayKeyFormat = new Intl.DateTimeFormat('en-CA', { timeZone: TIME_ZONE, year: 'numeric', month: '2-digit', day: '2-digit' });
const monthDayFormat = new Intl.DateTimeFormat('ko-KR', { timeZone: TIME_ZONE, month: 'long', day: 'numeric' });

export const dateWithWeekdayFormat = new Intl.DateTimeFormat('ko-KR', {
  timeZone: TIME_ZONE,
  month: 'long',
  day: 'numeric',
  weekday: 'long',
});

export const clockFormat = new Intl.DateTimeFormat('ko-KR', {
  timeZone: TIME_ZONE,
  hour: 'numeric',
  minute: '2-digit',
});

/** 한국 시간 기준 "오늘" / "어제" / "11월 22일" */
export function relativeDay(moment: Date, now: Date = new Date()): string {
  const day = dayKeyFormat.format(moment);
  if (day === dayKeyFormat.format(now)) return '오늘';
  const yesterday = new Date(now.getTime() - 24 * 60 * 60 * 1000);
  if (day === dayKeyFormat.format(yesterday)) return '어제';
  return monthDayFormat.format(moment);
}

/** "오늘 오후 7:30" */
export function relativeDateTime(moment: Date, now: Date = new Date()): string {
  return `${relativeDay(moment, now)} ${clockFormat.format(moment)}`;
}
