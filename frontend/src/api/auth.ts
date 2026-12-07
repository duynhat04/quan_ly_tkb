import { useQuery } from '@tanstack/react-query';

import { ApiError, api } from './client.ts';
import { LEVEL_SHORT } from '../lib/labels.ts';
import type { Me, SchoolYear } from './types.ts';

export const ME_KEY = ['me'] as const;

/** Người đang đăng nhập; null nếu chưa đăng nhập (401). */
export async function fetchMe(): Promise<Me | null> {
  try {
    return await api.get<Me>('/api/auth/me');
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) return null;
    throw error;
  }
}

export function useMe() {
  return useQuery({ queryKey: ME_KEY, queryFn: fetchMe, retry: false, staleTime: 60_000 });
}

export function can(me: Me | null | undefined, permission: string): boolean {
  return Boolean(me?.permissions.includes(permission));
}

/** Người quản lý (không chỉ là GV): thấy trang tổng quan thay vì vào thẳng TKB của mình. */
export function isManager(me: Me | null | undefined): boolean {
  return Boolean(me?.roles.some((r) => ['admin', 'principal', 'vice_principal'].includes(r.code)));
}

export function roleText(me: Me): string {
  return me.roles
    .map((r) => (r.school_level ? `${r.label} ${LEVEL_SHORT[r.school_level]}` : r.label))
    .join(', ');
}

export function useSchoolYears() {
  return useQuery({
    queryKey: ['school-years'],
    queryFn: () => api.get<SchoolYear[]>('/api/school-years'),
    staleTime: 5 * 60_000,
  });
}

export const PERM = {
  timetableView: 'timetable.view',
  catalogView: 'catalog.view',
  contactView: 'contact.view',
  catalogWrite: 'catalog.write',
  importRun: 'import.run',
  timetableImport: 'timetable.import',
  usersManage: 'users.manage',
  schoolYearsManage: 'school_years.manage',
  classLinksView: 'class_links.view',
  classLinksManage: 'class_links.manage',
  auditView: 'audit.view',
  availabilityReview: 'availability.review',
  eventsManage: 'events.manage',
  constraintsView: 'constraints.view',
  constraintsWrite: 'constraints.write',
  constraintsLocked: 'constraints.locked',
  constraintsPropose: 'constraints.propose',
  timetableSolve: 'timetable.solve',
  timetableReview: 'timetable.review',
  timetableApprove: 'timetable.approve',
  weeklyView: 'weekly.view',
  weeklyManage: 'weekly.manage',
  swapRequest: 'swap.request',
  exportManage: 'export.manage',
} as const;
