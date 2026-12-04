import { useQuery } from '@tanstack/react-query';

import { api } from './client.ts';

/** Danh sách một danh mục của năm học (periods, teachers, classes…). */
export function useCatalog<T>(yearId: number | null | undefined, path: string, enabled = true) {
  return useQuery({
    queryKey: ['catalog', yearId, path],
    queryFn: () => api.get<T[]>(`/api/school-years/${yearId}/${path}`),
    enabled: Boolean(yearId) && enabled,
    staleTime: 60_000,
  });
}
