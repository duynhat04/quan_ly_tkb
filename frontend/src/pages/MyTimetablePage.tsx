import { useQuery } from '@tanstack/react-query';
import { Link, useLocation } from 'react-router-dom';

import { ApiError, api, errorMessage } from '../api/client.ts';
import type { TimetableView } from '../api/types.ts';
import { TimetableDisplay } from '../components/TimetableDisplay.tsx';
import { Alert, PageHeader, Spinner } from '../components/ui.tsx';
import { usePrintPageSize } from '../lib/print.ts';
import { useWeekParam } from '../lib/week.ts';

export default function MyTimetablePage() {
  usePrintPageSize('A4 landscape');
  const location = useLocation();
  const justChanged = Boolean(
    (location.state as { passwordChanged?: boolean } | null)?.passwordChanged,
  );
  const [week, setWeek] = useWeekParam();
  const { data, isPending, error } = useQuery({
    queryKey: ['timetable', 'me', week],
    queryFn: () => api.get<TimetableView>('/api/timetable/me', week ? { week } : undefined),
    placeholderData: (previous) => previous,
  });

  return (
    <div>
      {justChanged && (
        <Alert tone="success" className="mb-4 print:hidden">
          Đã đổi mật khẩu. Lần sau hãy đăng nhập bằng mật khẩu mới.
        </Alert>
      )}
      {isPending ? (
        <Spinner />
      ) : error ? (
        error instanceof ApiError && error.code === 'no_teacher' ? (
          <Alert tone="info" title="Tài khoản chưa gắn với giáo viên nào">
            {error.message} Bạn vẫn xem được TKB các lớp ở{' '}
            <Link to="/tkb" className="font-medium underline">
              Tra cứu TKB
            </Link>
            .
          </Alert>
        ) : (
          <Alert tone="error">{errorMessage(error)}</Alert>
        )
      ) : (
        <>
          <PageHeader
            title="TKB của tôi"
            subtitle={`${data.title}${data.subtitle ? ` · ${data.subtitle}` : ''} · Năm học ${data.school_year_name}`}
          />
          <TimetableDisplay
            view={data}
            printHeader="Trường TH&THCS Điềm He"
            onWeekChange={setWeek}
          />
        </>
      )}
    </div>
  );
}
