const SENDER_NAME_KEY = 'jaljinaeni.sender_name';

// 개인 브라우저 저장소는 막혀 있을 수 있어서(사생활 보호 모드 등) 실패해도 화면은 그대로 동작하게 한다.
export function loadSenderName(): string {
  try {
    return window.localStorage.getItem(SENDER_NAME_KEY) ?? '';
  } catch {
    return '';
  }
}

export function saveSenderName(senderName: string): void {
  try {
    window.localStorage.setItem(SENDER_NAME_KEY, senderName);
  } catch {
    // 저장이 안 되면 다음에 이름을 한 번 더 쓰면 된다.
  }
}
