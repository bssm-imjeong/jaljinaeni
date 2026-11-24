/** 한글 받침에 따라 조사와 호칭을 붙인다. "도윤" → "도윤이가", "민수" → "민수가" */

function hasFinalConsonant(word: string): boolean {
  const last = word.trim().at(-1);
  if (!last) return false;
  const code = last.charCodeAt(0);
  // 한글 음절(가~힣)이 아니면 받침이 없는 것으로 본다.
  if (code < 0xac00 || code > 0xd7a3) return false;
  return (code - 0xac00) % 28 !== 0;
}

/** 사람 이름을 부르는 말로: 받침이 있으면 "이"를 붙인다. "도윤" → "도윤이" */
export function callName(name: string): string {
  return hasFinalConsonant(name) ? `${name}이` : name;
}

/** "도윤이가", "민수가" */
export function withSubject(name: string): string {
  return `${callName(name)}가`;
}

/** "할머니 우체통" → "할머니". 우체통 이름에서 받는 분 호칭을 꺼낸다. */
export function ownerOfMailbox(mailboxName: string): string {
  const owner = mailboxName.replace(/\s*우체통$/, '').trim();
  return owner || mailboxName;
}
