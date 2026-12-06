/**
 * 우체통 QR에서 등록 코드를 꺼낸다.
 * QR에는 "https://jal.imjemin.co.kr/join/{코드}"가 들어 있다. 코드만 들어 있어도 받아 준다.
 */
export function extractJoinCode(scannedText: string): string | null {
  const text = scannedText.trim();
  const match = text.match(/\/join\/([A-Za-z0-9_-]+)/);
  if (match) {
    return match[1];
  }
  // 서버 등록 코드는 URL에 안전한 문자 43자다. 너무 짧은 글자는 다른 QR로 본다.
  return /^[A-Za-z0-9_-]{20,64}$/.test(text) ? text : null;
}
