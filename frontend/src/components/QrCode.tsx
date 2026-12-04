import QRCode from 'qrcode';
import { useMemo } from 'react';

/**
 * Mã QR dạng SVG, tạo ngay trên trình duyệt (không gửi link ra dịch vụ ngoài).
 * Vẽ đồng bộ nên in ngay được (phiếu dán cửa lớp), nét sắc ở mọi cỡ giấy.
 */
export function QrCode({
  value,
  size = 160,
  className,
}: {
  value: string;
  size?: number;
  className?: string;
}) {
  const { path, dimension } = useMemo(() => {
    const qr = QRCode.create(value, { errorCorrectionLevel: 'M' });
    const count = qr.modules.size;
    const margin = 2;
    let d = '';
    for (let row = 0; row < count; row++) {
      for (let col = 0; col < count; col++) {
        if (qr.modules.get(row, col)) d += `M${col + margin} ${row + margin}h1v1h-1z`;
      }
    }
    return { path: d, dimension: count + margin * 2 };
  }, [value]);

  return (
    <svg
      viewBox={`0 0 ${dimension} ${dimension}`}
      width={size}
      height={size}
      className={className}
      shapeRendering="crispEdges"
      role="img"
      aria-label={`Mã QR: ${value}`}
    >
      <rect width={dimension} height={dimension} fill="#fff" />
      <path d={path} fill="#000" />
    </svg>
  );
}
