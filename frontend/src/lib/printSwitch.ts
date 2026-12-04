import { useEffect, useState } from 'react';
import { flushSync } from 'react-dom';

/**
 * Trang có hai loại bản in (ví dụ TKB A4 ngang và phiếu QR A4 dọc):
 * đổi sang loại cần in, vẽ lại ngay, gọi lệnh in, in xong trả về loại mặc định.
 */
export function usePrintSwitch<T extends string>(defaultKind: T) {
  const [kind, setKind] = useState<T>(defaultKind);

  useEffect(() => {
    const reset = () => setKind(defaultKind);
    window.addEventListener('afterprint', reset);
    return () => window.removeEventListener('afterprint', reset);
  }, [defaultKind]);

  const print = (next: T) => {
    flushSync(() => setKind(next));
    window.print();
  };

  return { kind, print };
}
