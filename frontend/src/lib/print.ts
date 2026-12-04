import { useLayoutEffect } from 'react';

/**
 * Đặt khổ giấy khi in cho trang đang mở, ví dụ 'A4 landscape' (TKB) hay 'A4 portrait' (phiếu QR).
 * Gỡ bỏ khi rời trang để trang khác dùng khổ của mình.
 */
export function usePrintPageSize(size: string, margin = '10mm'): void {
  // useLayoutEffect: khổ giấy đổi ngay trong lần vẽ, kịp trước khi gọi window.print()
  useLayoutEffect(() => {
    const style = document.createElement('style');
    style.dataset.printSize = size;
    style.textContent = `@page { size: ${size}; margin: ${margin}; }`;
    document.head.appendChild(style);
    return () => style.remove();
  }, [size, margin]);
}

/** Địa chỉ gốc dùng cho link công khai và mã QR (VITE_PUBLIC_BASE_URL nếu có, không thì địa chỉ đang mở). */
export function publicUrl(path: string): string {
  const configured = (import.meta.env.VITE_PUBLIC_BASE_URL as string | undefined)?.trim();
  const base = configured ? configured.replace(/\/+$/, '') : window.location.origin;
  return `${base}${path}`;
}
