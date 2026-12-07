import { useQuery } from '@tanstack/react-query';
import { useMemo } from 'react';
import { useSearchParams } from 'react-router-dom';

import { useMe } from '../api/auth.ts';
import { useCatalog } from '../api/catalog.ts';
import { api, errorMessage } from '../api/client.ts';
import type { Room, SchoolClass, Teacher, TimetableView } from '../api/types.ts';
import { DoorSheet, PublicLinkBox } from '../components/DoorSheet.tsx';
import { TimetableDisplay } from '../components/TimetableDisplay.tsx';
import { Alert, Card, PageHeader, Spinner, inputClass } from '../components/ui.tsx';
import { cx } from '../lib/cx.ts';
import { usePrintPageSize } from '../lib/print.ts';
import { usePrintSwitch } from '../lib/printSwitch.ts';
import { useWeekParam } from '../lib/week.ts';

type Kind = 'lop' | 'gv' | 'phong';

const KINDS: { value: Kind; label: string; api: string }[] = [
  { value: 'lop', label: 'Theo lớp', api: 'classes' },
  { value: 'gv', label: 'Theo giáo viên', api: 'teachers' },
  { value: 'phong', label: 'Theo phòng', api: 'rooms' },
];

export default function LookupPage() {
  const { data: me } = useMe();
  const yearId = me?.school_year?.id;
  const [params, setParams] = useSearchParams();
  const kind = (
    KINDS.some((k) => k.value === params.get('loai')) ? params.get('loai') : 'lop'
  ) as Kind;
  const id = Number(params.get('id')) || null;
  const [week, setWeek] = useWeekParam();

  const classes = useCatalog<SchoolClass>(yearId, 'classes', kind === 'lop');
  const teachers = useCatalog<Teacher>(yearId, 'teachers', kind === 'gv');
  const rooms = useCatalog<Room>(yearId, 'rooms', kind === 'phong');

  const options = useMemo(() => {
    if (kind === 'lop') {
      const groups = new Map<number, { value: number; label: string }[]>();
      for (const c of [...(classes.data ?? [])].sort((a, b) => a.code.localeCompare(b.code))) {
        groups.set(c.grade, [...(groups.get(c.grade) ?? []), { value: c.id, label: c.name }]);
      }
      return [...groups.entries()]
        .sort(([a], [b]) => a - b)
        .map(([grade, items]) => ({ group: `Khối ${grade}`, items }));
    }
    if (kind === 'gv') {
      const items = [...(teachers.data ?? [])]
        .sort((a, b) => lastName(a.full_name).localeCompare(lastName(b.full_name), 'vi'))
        .map((t) => ({ value: t.id, label: `${t.full_name} (${t.code})` }));
      return [{ group: 'Giáo viên', items }];
    }
    const items = (rooms.data ?? []).map((r) => ({ value: r.id, label: `${r.name} (${r.code})` }));
    return [{ group: 'Phòng', items }];
  }, [kind, classes.data, teachers.data, rooms.data]);

  const listLoading =
    (kind === 'lop' && classes.isPending) ||
    (kind === 'gv' && teachers.isPending) ||
    (kind === 'phong' && rooms.isPending);

  const apiKind = KINDS.find((k) => k.value === kind)!.api;
  const view = useQuery({
    queryKey: ['timetable', apiKind, id, week],
    queryFn: () =>
      api.get<TimetableView>(`/api/timetable/${apiKind}/${id}`, week ? { week } : undefined),
    enabled: id !== null,
    placeholderData: (previous, query) => (query?.queryKey[2] === id ? previous : undefined),
  });

  const { kind: printing, print } = usePrintSwitch<'timetable' | 'sheet'>('timetable');
  usePrintPageSize(
    printing === 'sheet' ? 'A4 portrait' : 'A4 landscape',
    printing === 'sheet' ? '8mm' : '10mm',
  );

  if (!yearId) {
    return (
      <Alert tone="warning" title="Chưa có năm học hiện hành">
        Quản trị cần tạo năm học và nhập danh mục trước.
      </Alert>
    );
  }

  return (
    <div>
      <div className="print:hidden">
        <PageHeader
          title="Tra cứu thời khóa biểu"
          subtitle="Chọn lớp, giáo viên hoặc phòng để xem."
        />
        <Card className="mb-4">
          <div className="mb-3 grid grid-cols-3 gap-1 rounded-xl bg-slate-100 p-1" role="tablist">
            {KINDS.map((k) => (
              <button
                key={k.value}
                type="button"
                role="tab"
                aria-selected={kind === k.value}
                onClick={() => setParams({ loai: k.value })}
                className={cx(
                  'rounded-lg px-2 py-2 text-sm font-medium',
                  kind === k.value ? 'bg-white text-blue-800 shadow-sm' : 'text-slate-600',
                )}
              >
                {k.label}
              </button>
            ))}
          </div>
          <select
            className={inputClass}
            value={id ?? ''}
            disabled={listLoading}
            onChange={(e) => {
              const next: Record<string, string> = { loai: kind };
              if (e.target.value) next.id = e.target.value;
              if (week) next.tuan = week;
              setParams(next);
            }}
            aria-label="Chọn đối tượng xem TKB"
          >
            <option value="">{listLoading ? 'Đang tải danh sách…' : '— Chọn —'}</option>
            {options.map((group) => (
              <optgroup key={group.group} label={group.group}>
                {group.items.map((item) => (
                  <option key={item.value} value={item.value}>
                    {item.label}
                  </option>
                ))}
              </optgroup>
            ))}
          </select>
        </Card>
      </div>

      {id === null ? null : view.isPending ? (
        <Spinner />
      ) : view.isError ? (
        <Alert tone="error">{errorMessage(view.error)}</Alert>
      ) : (
        <>
          <div className="mb-3 print:hidden">
            <h2 className="text-lg font-semibold">{view.data.title}</h2>
            {view.data.subtitle && <p className="text-sm text-slate-600">{view.data.subtitle}</p>}
          </div>
          <TimetableDisplay
            view={view.data}
            printHeader="Trường TH&THCS Điềm He"
            printable={printing === 'timetable'}
            onWeekChange={setWeek}
          />
          {view.data.kind === 'class' && view.data.public_path && (
            <>
              <Card className="mt-4 print:hidden">
                <PublicLinkBox path={view.data.public_path} onPrintSheet={() => print('sheet')} />
              </Card>
              {printing === 'sheet' && (
                <div className="hidden print:block">
                  <DoorSheet
                    classCode={view.data.title.replace(/^Lớp\s+/, '')}
                    homeroomName={view.data.subtitle?.replace(/^GVCN:\s*/, '')}
                    schoolYearName={view.data.school_year_name}
                    path={view.data.public_path}
                  />
                </div>
              )}
            </>
          )}
        </>
      )}
    </div>
  );
}

/** Sắp GV theo tên (chữ cuối), như sổ điểm danh. */
function lastName(fullName: string): string {
  const parts = fullName.trim().split(/\s+/);
  return `${parts[parts.length - 1]} ${fullName}`;
}
