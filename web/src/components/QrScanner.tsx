import { useEffect, useId, useRef, useState } from 'react';
import { Html5Qrcode } from 'html5-qrcode';

interface QrScannerProps {
  /** QR을 읽으면 그 글자를 넘긴다. true를 돌려주면 스캔을 멈춘다. */
  onScan: (text: string) => boolean;
}

/** 폰 뒤쪽 카메라로 QR을 읽는다 (피그마 "09 내 우체통 연결"의 네모 칸). */
export function QrScanner({ onScan }: QrScannerProps) {
  const elementId = `qr-${useId().replace(/:/g, '')}`;
  const onScanRef = useRef(onScan);
  const [cameraError, setCameraError] = useState(false);

  useEffect(() => {
    onScanRef.current = onScan;
  }, [onScan]);

  useEffect(() => {
    const scanner = new Html5Qrcode(elementId, { verbose: false });
    let stopped = false;

    const stop = () => {
      if (stopped || !scanner.isScanning) return;
      stopped = true;
      scanner.stop().catch(() => undefined);
    };

    scanner
      .start(
        { facingMode: 'environment' },
        { fps: 10, qrbox: { width: 220, height: 220 } },
        (text) => {
          if (onScanRef.current(text)) stop();
        },
        () => undefined, // 한 장면에서 QR을 못 찾는 건 오류가 아니다.
      )
      .catch(() => setCameraError(true));

    return stop;
  }, [elementId]);

  return (
    <div className="relative aspect-square w-full overflow-hidden rounded-card bg-cocoa">
      <div id={elementId} className="size-full [&_video]:size-full [&_video]:object-cover" />
      {/* 피그마의 네모 모서리 */}
      <div aria-hidden className="pointer-events-none absolute inset-[18%]">
        <span className="absolute top-0 left-0 size-10 rounded-tl-2xl border-t-4 border-l-4 border-paper" />
        <span className="absolute top-0 right-0 size-10 rounded-tr-2xl border-t-4 border-r-4 border-paper" />
        <span className="absolute bottom-0 left-0 size-10 rounded-bl-2xl border-b-4 border-l-4 border-paper" />
        <span className="absolute right-0 bottom-0 size-10 rounded-br-2xl border-r-4 border-b-4 border-paper" />
      </div>
      <p className="absolute inset-x-0 bottom-4 text-center text-sm font-bold text-paper">
        {cameraError ? '카메라를 켜지 못했어요. 카메라 권한을 확인해 주세요' : 'QR을 네모 안에 맞춰 주세요'}
      </p>
    </div>
  );
}
