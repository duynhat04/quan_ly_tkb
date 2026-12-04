/** Ghép tên lớp CSS, bỏ qua giá trị rỗng/false. */
export function cx(...names: (string | false | null | undefined)[]): string {
  return names.filter(Boolean).join(' ');
}
