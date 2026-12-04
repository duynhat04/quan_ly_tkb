import { useState } from 'react';
import { NavLink, Outlet } from 'react-router-dom';

import { useMe, useSchoolYears } from '../../api/auth.ts';
import { PageHeader, inputClass } from '../../components/ui.tsx';
import { cx } from '../../lib/cx.ts';
import type { CatalogContext } from './context.ts';
import { ENTITIES } from './entities.ts';

const EXTRA_TABS = [
  { to: 'dinh-muc', label: 'Định mức' },
  { to: 'nam-hoc', label: 'Năm học' },
];

export default function CatalogLayout() {
  const { data: me } = useMe();
  const years = useSchoolYears();
  const [chosen, setChosen] = useState<number | null>(null);
  if (!me) return null;

  const yearId = chosen ?? me.school_year?.id ?? null;
  const year = years.data?.find((y) => y.id === yearId) ?? null;
  const context: CatalogContext = { me, yearId, year };

  return (
    <div>
      <PageHeader
        title="Danh mục"
        subtitle="Dữ liệu dùng để lập và tra cứu TKB, theo từng năm học."
        actions={
          (years.data?.length ?? 0) > 0 && (
            <select
              className={cx(inputClass, 'w-auto py-2')}
              value={yearId ?? ''}
              onChange={(e) => setChosen(Number(e.target.value) || null)}
              aria-label="Năm học"
            >
              {years.data!.map((y) => (
                <option key={y.id} value={y.id}>
                  Năm học {y.name}
                  {y.is_current ? ' (hiện hành)' : ''}
                </option>
              ))}
            </select>
          )
        }
      />
      <nav className="-mx-3 mb-4 flex gap-1 overflow-x-auto px-3 pb-1 sm:mx-0 sm:flex-wrap sm:px-0">
        {[...ENTITIES.map((e) => ({ to: e.slug, label: e.title })), ...EXTRA_TABS].map((tab) => (
          <NavLink
            key={tab.to}
            to={tab.to}
            className={({ isActive }) =>
              cx(
                'rounded-lg px-3 py-1.5 text-sm font-medium whitespace-nowrap',
                isActive
                  ? 'bg-blue-700 text-white'
                  : 'bg-white text-slate-700 ring-1 ring-slate-200 hover:bg-slate-50',
              )
            }
          >
            {tab.label}
          </NavLink>
        ))}
      </nav>
      <Outlet context={context} />
    </div>
  );
}
