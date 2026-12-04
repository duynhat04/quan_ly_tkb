import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';
import { Navigate, useNavigate, useSearchParams } from 'react-router-dom';

import { ME_KEY, useMe } from '../api/auth.ts';
import { api, errorMessage } from '../api/client.ts';
import type { Me } from '../api/types.ts';
import { HealthBadge } from '../components/HealthBadge.tsx';
import { Alert, Button, Field, Spinner, inputClass } from '../components/ui.tsx';

/** Chỉ cho chuyển tiếp tới đường dẫn trong ứng dụng (chặn chuyển ra trang ngoài). */
function safeNext(value: string | null): string {
  if (!value || !value.startsWith('/') || value.startsWith('//')) return '/';
  return value;
}

export default function LoginPage() {
  const { data: me, isPending } = useMe();
  const [params] = useSearchParams();
  const next = safeNext(params.get('next'));
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);

  const login = useMutation({
    mutationFn: () => api.post<Me>('/api/auth/login', { username: username.trim(), password }),
    onSuccess: (data) => {
      queryClient.setQueryData(ME_KEY, data);
      navigate(data.must_change_password ? '/doi-mat-khau' : next, { replace: true });
    },
  });

  if (isPending) return <Spinner />;
  if (me && !login.isPending && !login.isSuccess) return <Navigate to={next} replace />;

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!username.trim() || !password) return;
    login.mutate();
  };

  return (
    <div className="flex min-h-dvh flex-col bg-slate-100">
      <header className="bg-blue-700 px-4 pt-10 pb-16 text-center text-white">
        <p className="text-sm text-blue-100">Trường TH&amp;THCS Điềm He</p>
        <h1 className="mt-1 text-2xl font-semibold">Thời khóa biểu</h1>
      </header>
      <main className="mx-auto -mt-10 w-full max-w-sm flex-1 px-4">
        <form
          onSubmit={submit}
          className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-md"
        >
          <h2 className="text-lg font-semibold">Đăng nhập</h2>
          {login.isError && <Alert tone="error">{errorMessage(login.error)}</Alert>}
          <Field label="Tên đăng nhập">
            <input
              className={inputClass}
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              autoComplete="username"
              autoCapitalize="none"
              autoCorrect="off"
              spellCheck={false}
              required
              autoFocus
            />
          </Field>
          <Field label="Mật khẩu">
            <div className="relative">
              <input
                className={`${inputClass} pr-16`}
                type={showPassword ? 'text' : 'password'}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                autoComplete="current-password"
                required
              />
              <button
                type="button"
                onClick={() => setShowPassword((v) => !v)}
                className="absolute inset-y-0 right-0 px-3 text-sm font-medium text-blue-700"
              >
                {showPassword ? 'Ẩn' : 'Hiện'}
              </button>
            </div>
          </Field>
          <Button type="submit" size="lg" className="w-full" disabled={login.isPending}>
            {login.isPending ? 'Đang đăng nhập…' : 'Đăng nhập'}
          </Button>
          <p className="text-center text-xs text-slate-500">
            Quên mật khẩu? Hãy nhờ quản trị đặt lại mật khẩu cho bạn.
          </p>
        </form>
        <HealthBadge className="mt-6 text-center" />
      </main>
    </div>
  );
}
