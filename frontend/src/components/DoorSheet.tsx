import { useState } from 'react';

import { publicUrl } from '../lib/print.ts';
import { QrCode } from './QrCode.tsx';

/** Phiếu dán cửa lớp (A4 dọc): tên lớp, mã QR lớn, link, hướng dẫn cho phụ huynh. */
export function DoorSheet({
  classCode,
  homeroomName,
  schoolYearName,
  path,
}: {
  classCode: string;
  homeroomName?: string | null;
  schoolYearName?: string | null;
  path: string;
}) {
  const url = publicUrl(path);
  return (
    <article className="flex h-[275mm] flex-col items-center justify-between break-after-page py-6 text-center text-slate-900">
      <div>
        <p className="text-lg font-medium tracking-wide uppercase">Trường TH&amp;THCS Điềm He</p>
        {schoolYearName && <p className="text-base">Năm học {schoolYearName}</p>}
      </div>
      <div>
        <p className="text-3xl font-semibold">THỜI KHÓA BIỂU</p>
        <p className="mt-2 text-[72pt] leading-none font-bold">Lớp {classCode}</p>
        {homeroomName && <p className="mt-3 text-xl">GVCN: {homeroomName}</p>}
      </div>
      <QrCode value={url} size={300} className="h-[110mm] w-[110mm]" />
      <div className="space-y-2">
        <p className="text-xl font-semibold">
          Quét mã QR bằng camera điện thoại để xem TKB của lớp
        </p>
        <p className="text-base">
          Không cần đăng nhập. TKB luôn là bản mới nhất nhà trường đã ban hành.
        </p>
        <p className="text-sm break-all text-slate-600">{url}</p>
      </div>
    </article>
  );
}

/** Ô "Link cho phụ huynh": mã QR, sao chép link, mở thử, in phiếu. */
export function PublicLinkBox({ path, onPrintSheet }: { path: string; onPrintSheet?: () => void }) {
  const url = publicUrl(path);
  const [copied, setCopied] = useState(false);

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(url);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      window.prompt('Sao chép link này:', url);
    }
  };

  return (
    <div className="flex flex-col gap-4 sm:flex-row sm:items-center">
      <QrCode value={url} size={128} className="mx-auto shrink-0 sm:mx-0" />
      <div className="min-w-0 flex-1">
        <p className="text-sm font-medium text-slate-700">Link xem TKB cho học sinh/phụ huynh</p>
        <p className="mt-1 text-sm break-all text-blue-800">{url}</p>
        <div className="mt-3 flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => void copy()}
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm font-medium hover:bg-slate-50"
          >
            {copied ? 'Đã sao chép ✓' : 'Sao chép link'}
          </button>
          <a
            href={path}
            target="_blank"
            rel="noreferrer"
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm font-medium hover:bg-slate-50"
          >
            Mở thử
          </a>
          {onPrintSheet && (
            <button
              type="button"
              onClick={onPrintSheet}
              className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm font-medium hover:bg-slate-50"
            >
              In phiếu dán cửa lớp
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
