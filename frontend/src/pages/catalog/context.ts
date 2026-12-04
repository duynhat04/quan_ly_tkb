import { useOutletContext } from 'react-router-dom';

import type { Me, SchoolYear } from '../../api/types.ts';

export interface CatalogContext {
  me: Me;
  yearId: number | null;
  year: SchoolYear | null;
}

export function useCatalogContext(): CatalogContext {
  return useOutletContext<CatalogContext>();
}
