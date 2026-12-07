/** Thời gian, phạm vi gửi lên API: bỏ các phần rỗng (rỗng = không giới hạn). */
import type { ScopeSpec, TimeSpec } from '../api/types.ts';

/** Bỏ các phần rỗng để gửi lên gọn (rỗng = không giới hạn). */
export function cleanTime(time: TimeSpec): TimeSpec {
  const result: TimeSpec = {};
  if (time.days?.length) result.days = [...time.days].sort();
  if (time.sessions?.length) result.sessions = time.sessions;
  if (time.periods?.length) result.periods = [...time.periods].sort((a, b) => a - b);
  if (time.clock_from && time.clock_to) {
    result.clock_from = time.clock_from;
    result.clock_to = time.clock_to;
  }
  return result;
}

export function cleanScope(scope: ScopeSpec): ScopeSpec {
  return Object.fromEntries(
    Object.entries(scope).filter(([, v]) => Array.isArray(v) && v.length > 0),
  ) as ScopeSpec;
}
