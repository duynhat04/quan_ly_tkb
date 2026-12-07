/** Tuần học (thứ Hai → thứ Bảy): đọc/ghi tuần đang xem trên URL (?tuan=yyyy-mm-dd), ngày của
 * từng thứ, nhãn và màu cho các loại thay đổi so với TKB gốc. */
import { useSearchParams } from 'react-router-dom';

/** yyyy-mm-dd cộng n ngày (tính theo lịch, không theo múi giờ). */
export function addDays(iso: string, days: number): string {
  const [y, m, d] = iso.split('-').map(Number);
  const date = new Date(Date.UTC(y, m - 1, d + days));
  return date.toISOString().slice(0, 10);
}

/** Ngày của thứ `day` (1 = thứ Hai) trong tuần bắt đầu `weekStart`, dạng dd/mm. */
export function dayDateShort(weekStart: string, day: number): string {
  const iso = addDays(weekStart, day - 1);
  return `${iso.slice(8, 10)}/${iso.slice(5, 7)}`;
}

/** Tuần đang xem trên URL (?tuan=); null = để máy chủ chọn tuần mặc định. */
export function useWeekParam(): [string | null, (week: string) => void] {
  const [params, setParams] = useSearchParams();
  const value = params.get('tuan');
  const week = value && /^\d{4}-\d{2}-\d{2}$/.test(value) ? value : null;
  const setWeek = (next: string) => {
    const copy = new URLSearchParams(params);
    copy.set('tuan', next);
    setParams(copy, { replace: true });
  };
  return [week, setWeek];
}

/** Màu thẻ thay đổi (thẻ nhỏ trên ô TKB). */
export const CHANGE_STYLE: Record<string, string> = {
  moved: 'bg-sky-100 text-sky-800',
  substitute: 'bg-violet-100 text-violet-800',
  needs_substitute: 'bg-red-100 text-red-800',
  makeup: 'bg-emerald-100 text-emerald-800',
  cancelled: 'bg-slate-200 text-slate-700',
  away: 'bg-amber-100 text-amber-800',
};

export const CHANGE_LABELS: Record<string, string> = {
  moved: 'Đổi tiết',
  substitute: 'Dạy thay',
  needs_substitute: 'Cần dạy thay',
  makeup: 'Dạy bù',
  cancelled: 'Nghỉ',
  away: 'Vắng',
};

/** Hôm nay theo giờ Việt Nam, dạng yyyy-mm-dd. */
export function todayIso(): string {
  return new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Ho_Chi_Minh' }).format(new Date());
}

/** Thứ Hai của tuần chứa ngày `iso`. */
export function weekStartOf(iso: string): string {
  const [y, m, d] = iso.split('-').map(Number);
  const weekday = new Date(Date.UTC(y, m - 1, d)).getUTCDay(); // 0 = Chủ nhật
  return addDays(iso, weekday === 0 ? -6 : 1 - weekday);
}

/** "14/12 – 19/12/2026" */
export function weekText(weekStart: string): string {
  const end = addDays(weekStart, 5);
  return `${dayDateShort(weekStart, 1)} – ${end.slice(8, 10)}/${end.slice(5, 7)}/${end.slice(0, 4)}`;
}
