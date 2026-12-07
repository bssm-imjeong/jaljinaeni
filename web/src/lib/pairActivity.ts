import type { LetterListItem } from '../api/types';

export interface PairActivity {
  /** 내가 보낸 편지 중 인쇄됐지만 아직 안 읽은 편지 수 */
  unreadCount: number;
  /** 그중 가장 먼저 인쇄된 편지의 인쇄 시각. 며칠째 안 읽었는지 셀 때 쓴다. */
  oldestUnreadPrintedAt: string | null;
  /** 짝 우체통에서 온 마지막 버튼 답장 */
  lastReply: { content: string; at: string } | null;
  /** 내가 보낸 편지를 마지막으로 읽은 시각 */
  lastReadAt: string | null;
}

/** 편지함 목록(최신순)으로 짝 우체통 쪽 소식을 정리한다. 상대 화면에서 쓴다. */
export function summarizePairActivity(letters: LetterListItem[]): PairActivity {
  const sentLetters = letters.filter((letter) => letter.direction === 'sent');
  const unreadLetters = sentLetters.filter((letter) => letter.status === 'printed');
  const lastQuickReply = letters.find(
    (letter) => letter.direction === 'received' && letter.type === 'quick',
  );
  const readTimes = sentLetters
    .map((letter) => letter.read_at)
    .filter((readAt): readAt is string => readAt !== null)
    .sort();
  const unreadPrintedTimes = unreadLetters
    .map((letter) => letter.printed_at)
    .filter((printedAt): printedAt is string => printedAt !== null)
    .sort();

  return {
    unreadCount: unreadLetters.length,
    oldestUnreadPrintedAt: unreadPrintedTimes[0] ?? null,
    lastReply: lastQuickReply ? { content: lastQuickReply.content, at: lastQuickReply.created_at } : null,
    lastReadAt: readTimes.at(-1) ?? null,
  };
}
