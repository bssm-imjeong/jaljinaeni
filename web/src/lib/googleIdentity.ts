/**
 * 구글 로그인 버튼 (Google Identity Services).
 * 스크립트는 구글이 정한 주소에서만 받을 수 있어서 처음 쓸 때 한 번 불러온다.
 * 버튼을 누르면 구글이 ID 토큰(credential)을 주고, 그걸 서버 POST /api/auth/google로 보낸다.
 */

const GOOGLE_SCRIPT_URL = 'https://accounts.google.com/gsi/client';

interface GoogleCredentialResponse {
  credential: string;
}

interface GoogleAccountsId {
  initialize(options: { client_id: string; callback: (response: GoogleCredentialResponse) => void }): void;
  renderButton(
    element: HTMLElement,
    options: { theme: 'outline'; size: 'large'; text: 'continue_with'; shape: 'pill'; width: number; locale: string },
  ): void;
}

declare global {
  interface Window {
    google?: { accounts: { id: GoogleAccountsId } };
  }
}

export const GOOGLE_CLIENT_ID: string = import.meta.env.VITE_GOOGLE_CLIENT_ID ?? '';

let scriptPromise: Promise<GoogleAccountsId> | null = null;

function loadGoogleScript(): Promise<GoogleAccountsId> {
  if (window.google?.accounts?.id) {
    return Promise.resolve(window.google.accounts.id);
  }
  scriptPromise ??= new Promise((resolve, reject) => {
    const script = document.createElement('script');
    script.src = GOOGLE_SCRIPT_URL;
    script.async = true;
    script.onload = () =>
      window.google?.accounts?.id ? resolve(window.google.accounts.id) : reject(new Error('google script'));
    script.onerror = () => {
      scriptPromise = null;
      reject(new Error('google script'));
    };
    document.head.appendChild(script);
  });
  return scriptPromise;
}

/** element 자리에 구글 로그인 버튼을 그린다. 로그인하면 onCredential이 불린다. */
export async function renderGoogleButton(
  element: HTMLElement,
  onCredential: (credential: string) => void,
): Promise<void> {
  const googleId = await loadGoogleScript();
  googleId.initialize({
    client_id: GOOGLE_CLIENT_ID,
    callback: (response) => onCredential(response.credential),
  });
  googleId.renderButton(element, {
    theme: 'outline',
    size: 'large',
    text: 'continue_with',
    shape: 'pill',
    width: Math.min(element.clientWidth || 320, 400),
    locale: 'ko',
  });
}
