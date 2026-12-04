import { MutationCache, QueryCache, QueryClient } from '@tanstack/react-query';

import { ME_KEY } from './api/auth.ts';
import { ApiError } from './api/client.ts';

/**
 * Lỗi phiên dùng chung cho mọi yêu cầu:
 * - 401: phiên hết hạn → xóa thông tin đăng nhập, giao diện tự chuyển về trang đăng nhập
 * - password_change_required: hỏi lại /me để chuyển sang trang đổi mật khẩu
 */
function handleSessionError(error: unknown): void {
  if (!(error instanceof ApiError)) return;
  if (error.status === 401) {
    queryClient.setQueryData(ME_KEY, null);
  } else if (error.code === 'password_change_required') {
    void queryClient.invalidateQueries({ queryKey: ME_KEY });
  }
}

export const queryClient: QueryClient = new QueryClient({
  queryCache: new QueryCache({ onError: handleSessionError }),
  mutationCache: new MutationCache({ onError: handleSessionError }),
  defaultOptions: {
    queries: {
      // Lỗi 4xx (thiếu quyền, không tìm thấy…) hỏi lại cũng vậy: không thử lại
      retry: (count, error) =>
        !(error instanceof ApiError && error.status >= 400 && error.status < 500) && count < 2,
      refetchOnWindowFocus: false,
    },
  },
});
