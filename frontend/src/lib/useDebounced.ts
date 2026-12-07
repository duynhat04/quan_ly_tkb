import { useEffect, useState } from 'react';

/** Giá trị chỉ cập nhật sau khi ngừng thay đổi một lúc (tránh gọi API mỗi lần bấm). */
export function useDebounced<T>(value: T, delay = 300): T {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(value), delay);
    return () => clearTimeout(timer);
  }, [value, delay]);
  return debounced;
}
