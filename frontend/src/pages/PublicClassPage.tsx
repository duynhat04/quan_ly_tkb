import { useQuery } from '@tanstack/react-query';
import { useEffect } from 'react';
import { Link, useParams } from 'react-router-dom';

import { ApiError, api } from '../api/client.ts';
import type { TimetableView } from '../api/types.ts';
import { TimetableDisplay } from '../components/TimetableDisplay.tsx';
import { Alert, Button, Spinner } from '../components/ui.tsx';
import { isIos, isStandalone, useInstallPrompt } from '../lib/installPrompt.ts';
import { usePrintPageSize } from '../lib/print.ts';
import { forgetClassSlug, rememberClassSlug } from '../lib/publicClass.ts';
import { useWeekParam } from '../lib/week.ts';

/** Trang công khai cho học sinh/phụ huynh: không cần đăng nhập, chỉ TKB đã ban hành. */
export default function PublicClassPage() {
  usePrintPageSize('A4 landscape');
  const { slug = '' } = useParams();
  const [week, setWeek] = useWeekParam();
  const { data, isPending, error } = useQuery({
    queryKey: ['public-class', slug, week],
    queryFn: () =>
      api.get<TimetableView>(
        `/api/public/lop/${encodeURIComponent(slug)}`,
        week ? { week } : undefined,
      ),
    placeholderData: (previous) => previous,
    retry: (count, err) =>
      !(err instanceof ApiError && err.status < 500 && err.status > 0) && count < 2,
  });

  const gone = error instanceof ApiError && (error.status === 410 || error.status === 404);

  useEffect(() => {
    if (data) {
      rememberClassSlug(slug);
      document.title = `TKB ${data.title} – TH&THCS Điềm He`;
    }
    if (gone) forgetClassSlug(slug);
  }, [data, gone, slug]);

  return (
    <div className="min-h-dvh bg-slate-100 text-slate-900 print:bg-white">
      <header className="bg-blue-700 text-white print:hidden">
        <div className="mx-auto max-w-5xl px-4 py-4">
          <p className="text-xs text-blue-100">Trường TH&amp;THCS Điềm He</p>
          <h1 className="text-xl font-semibold">
            {data ? `Thời khóa biểu ${data.title}` : 'Thời khóa biểu'}
          </h1>
          {data && (
            <p className="text-sm text-blue-100">
              {data.subtitle ? `${data.subtitle} · ` : ''}Năm học {data.school_year_name}
            </p>
          )}
        </div>
      </header>
      <main className="mx-auto max-w-5xl px-3 py-4 sm:px-4 print:max-w-none print:p-0">
        {isPending ? (
          <Spinner />
        ) : error ? (
          <Alert
            tone={gone ? 'warning' : 'error'}
            title={
              error instanceof ApiError && error.status === 410
                ? 'Link không còn hiệu lực'
                : error instanceof ApiError && error.status === 404
                  ? 'Không tìm thấy TKB'
                  : 'Không tải được TKB'
            }
          >
            {error.message}
          </Alert>
        ) : (
          <>
            <InstallHint />
            <TimetableDisplay
              view={data}
              printHeader="Trường TH&THCS Điềm He"
              onWeekChange={setWeek}
            />
          </>
        )}
        <p className="mt-8 text-center text-xs text-slate-400 print:hidden">
          Giáo viên?{' '}
          <Link to="/dang-nhap" className="underline">
            Đăng nhập
          </Link>
        </p>
      </main>
    </div>
  );
}

function InstallHint() {
  const { canPrompt, prompt } = useInstallPrompt();
  if (isStandalone()) return null;
  if (canPrompt) {
    return (
      <div className="mb-4 flex items-center justify-between gap-3 rounded-xl border border-blue-200 bg-blue-50 px-4 py-3 print:hidden">
        <p className="text-sm text-blue-900">Lưu TKB ra màn hình chính để lần sau mở nhanh.</p>
        <Button size="sm" onClick={() => void prompt()}>
          Thêm vào màn hình chính
        </Button>
      </div>
    );
  }
  if (isIos()) {
    return (
      <p className="mb-4 rounded-xl border border-blue-200 bg-blue-50 px-4 py-3 text-sm text-blue-900 print:hidden">
        Mẹo: bấm nút <strong>Chia sẻ</strong> của Safari rồi chọn{' '}
        <strong>“Thêm vào MH chính”</strong> để lần sau mở TKB nhanh.
      </p>
    );
  }
  return null;
}
