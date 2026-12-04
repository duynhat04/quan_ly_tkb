const KEY = 'tkb.lastClassSlug';

/** Link lớp phụ huynh mở gần nhất (để mở app từ màn hình chính là vào thẳng TKB lớp). */
export function lastClassSlug(): string | null {
  try {
    return localStorage.getItem(KEY);
  } catch {
    return null;
  }
}

export function rememberClassSlug(slug: string): void {
  try {
    localStorage.setItem(KEY, slug);
  } catch {
    // Trình duyệt chặn lưu trữ: bỏ qua
  }
}

export function forgetClassSlug(slug: string): void {
  try {
    if (localStorage.getItem(KEY) === slug) localStorage.removeItem(KEY);
  } catch {
    // bỏ qua
  }
}
