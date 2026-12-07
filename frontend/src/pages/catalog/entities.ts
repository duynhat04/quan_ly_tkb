/**
 * Cấu hình các trang danh mục: mỗi danh mục gồm đường dẫn API, các trường của biểu mẫu,
 * cột hiển thị. Trang CatalogEntityPage dùng chung cho tất cả.
 */
import type { Department, Period, Room, SchoolClass, Subject, Teacher } from '../../api/types.ts';
import { LEVEL_LABELS, ROOM_TYPE_LABELS, SESSION_LABELS, levelLabel } from '../../lib/labels.ts';

export type RefName = 'departments' | 'teachers' | 'subjects' | 'rooms' | 'classes';

export interface Refs {
  departments: Department[];
  teachers: Teacher[];
  subjects: Subject[];
  rooms: Room[];
  classes: SchoolClass[];
}

export interface Option {
  value: string;
  label: string;
}

export type Row = Record<string, unknown> & { id: number };

export interface FieldDef {
  key: string;
  label: string;
  type: 'text' | 'number' | 'time' | 'bool' | 'select';
  required?: boolean;
  /** Ô trống gửi null (trường không bắt buộc) */
  nullable?: boolean;
  options?: (refs: Refs) => Option[];
  /** Nhãn cho lựa chọn trống của ô chọn */
  emptyLabel?: string;
  hint?: string;
  min?: number;
  max?: number;
  defaultValue?: string | boolean;
  /** Ẩn khỏi bảng danh sách */
  hideInTable?: boolean;
}

export interface EntityDef {
  slug: string;
  path: string;
  title: string;
  singular: string;
  refs: RefName[];
  fields: FieldDef[];
  sort: (a: Row, b: Row, refs: Refs) => number;
  /** Ô hiển thị trong bảng; mặc định lấy theo trường */
  cell?: (key: string, row: Row, refs: Refs) => string | null | undefined;
  /** Cột thêm (chỉ hiển thị) */
  extraColumns?: { key: string; label: string; value: (row: Row, refs: Refs) => string }[];
  rowWarning?: (row: Row) => string | null;
  note?: string;
}

const levelOptions: Option[] = [
  { value: 'primary', label: LEVEL_LABELS.primary },
  { value: 'secondary', label: LEVEL_LABELS.secondary },
];

const byCode = (a: Row, b: Row) =>
  String(a.code).localeCompare(String(b.code), 'vi', { numeric: true });

const nameOf = <T extends { id: number }>(
  list: T[],
  id: unknown,
  label: (item: T) => string,
): string => {
  const item = list.find((x) => x.id === id);
  return item ? label(item) : '';
};

const teacherOptions = (refs: Refs): Option[] =>
  [...refs.teachers]
    .sort((a, b) => a.code.localeCompare(b.code, 'vi', { numeric: true }))
    .map((t) => ({ value: String(t.id), label: `${t.code} – ${t.full_name}` }));

const classOptions = (refs: Refs): Option[] =>
  [...refs.classes]
    .sort((a, b) => a.code.localeCompare(b.code, 'vi', { numeric: true }))
    .map((c) => ({ value: String(c.id), label: c.code }));

const subjectOptions = (refs: Refs): Option[] =>
  [...refs.subjects]
    .sort((a, b) => a.name.localeCompare(b.name, 'vi'))
    .map((s) => ({ value: String(s.id), label: `${s.name} (${s.code})` }));

const gradeField: FieldDef = {
  key: 'grade',
  label: 'Khối',
  type: 'number',
  required: true,
  min: 1,
  max: 9,
};

export const ENTITIES: EntityDef[] = [
  {
    slug: 'khung-tiet',
    path: 'periods',
    title: 'Khung tiết',
    singular: 'tiết',
    refs: [],
    note: 'Tiểu học 35 phút/tiết, THCS 45 phút/tiết. Mỗi cấp, mỗi buổi đánh số tiết từ 1.',
    fields: [
      {
        key: 'school_level',
        label: 'Cấp',
        type: 'select',
        required: true,
        options: () => levelOptions,
      },
      {
        key: 'session',
        label: 'Buổi',
        type: 'select',
        required: true,
        options: () => [
          { value: 'morning', label: 'Sáng' },
          { value: 'afternoon', label: 'Chiều' },
        ],
      },
      { key: 'period_number', label: 'Tiết số', type: 'number', required: true, min: 1, max: 10 },
      { key: 'start_time', label: 'Bắt đầu', type: 'time', required: true },
      { key: 'end_time', label: 'Kết thúc', type: 'time', required: true },
    ],
    sort: (a, b) =>
      String(a.school_level).localeCompare(String(b.school_level)) ||
      String(b.session).localeCompare(String(a.session)) ||
      Number(a.period_number) - Number(b.period_number),
    cell: (key, row) => {
      if (key === 'school_level') return LEVEL_LABELS[row.school_level as 'primary'];
      if (key === 'session') return SESSION_LABELS[String(row.session)];
      if (key === 'start_time' || key === 'end_time') return String(row[key]).slice(0, 5);
      return undefined;
    },
    extraColumns: [
      {
        key: 'duration',
        label: 'Thời lượng',
        value: (row) => `${(row as unknown as Period).duration_minutes} phút`,
      },
    ],
    rowWarning: (row) => (row as unknown as Period).warning,
  },
  {
    slug: 'to-chuyen-mon',
    path: 'departments',
    title: 'Tổ chuyên môn',
    singular: 'tổ',
    refs: [],
    fields: [
      { key: 'code', label: 'Mã tổ', type: 'text', required: true },
      { key: 'name', label: 'Tên tổ', type: 'text', required: true },
    ],
    sort: byCode,
  },
  {
    slug: 'giao-vien',
    path: 'teachers',
    title: 'Giáo viên',
    singular: 'giáo viên',
    refs: ['departments'],
    note: 'Định mức: số tiết/tuần GV phải dạy. Số điện thoại chỉ BGH và quản trị xem được.',
    fields: [
      { key: 'code', label: 'Mã GV', type: 'text', required: true },
      { key: 'full_name', label: 'Họ và tên', type: 'text', required: true },
      {
        key: 'department_id',
        label: 'Tổ chuyên môn',
        type: 'select',
        nullable: true,
        emptyLabel: '— Chưa xếp tổ —',
        options: (refs) => refs.departments.map((d) => ({ value: String(d.id), label: d.name })),
      },
      { key: 'is_department_head', label: 'Tổ trưởng', type: 'bool', defaultValue: false },
      {
        key: 'weekly_quota',
        label: 'Định mức (tiết/tuần)',
        type: 'number',
        required: true,
        min: 0,
        max: 60,
      },
      {
        key: 'phone',
        label: 'Số điện thoại',
        type: 'text',
        nullable: true,
        hint: 'Không bắt buộc',
      },
      { key: 'teaches_primary', label: 'Dạy Tiểu học', type: 'bool', defaultValue: false },
      { key: 'teaches_secondary', label: 'Dạy THCS', type: 'bool', defaultValue: false },
    ],
    sort: byCode,
    cell: (key, row, refs) => {
      if (key === 'department_id')
        return nameOf(refs.departments, row.department_id, (d) => d.name);
      return undefined;
    },
    extraColumns: [
      {
        key: 'account',
        label: 'Tài khoản',
        value: (row) => ((row as unknown as Teacher).has_account ? 'Đã có' : 'Chưa có'),
      },
    ],
  },
  {
    slug: 'mon-hoc',
    path: 'subjects',
    title: 'Môn học',
    singular: 'môn',
    refs: [],
    note: 'Hoạt động cố định (Chào cờ, Sinh hoạt lớp) không bắt buộc có GV trong TKB.',
    fields: [
      { key: 'code', label: 'Mã môn', type: 'text', required: true },
      { key: 'name', label: 'Tên môn', type: 'text', required: true },
      {
        key: 'short_name',
        label: 'Tên viết tắt',
        type: 'text',
        nullable: true,
        hint: 'Dùng trên lưới TKB',
      },
      {
        key: 'school_level',
        label: 'Cấp',
        type: 'select',
        nullable: true,
        emptyLabel: 'Cả hai cấp',
        options: () => levelOptions,
      },
      {
        key: 'required_room_type',
        label: 'Cần phòng',
        type: 'select',
        nullable: true,
        emptyLabel: '— Không —',
        options: () =>
          Object.entries(ROOM_TYPE_LABELS)
            .filter(([value]) => value !== 'standard')
            .map(([value, label]) => ({ value, label })),
      },
      { key: 'is_fixed_activity', label: 'Hoạt động cố định', type: 'bool', defaultValue: false },
    ],
    sort: byCode,
    cell: (key, row) => {
      if (key === 'school_level') return levelLabel(row.school_level as string | null);
      if (key === 'required_room_type') {
        return row.required_room_type ? ROOM_TYPE_LABELS[String(row.required_room_type)] : '';
      }
      return undefined;
    },
  },
  {
    slug: 'phong',
    path: 'rooms',
    title: 'Phòng',
    singular: 'phòng',
    refs: [],
    fields: [
      { key: 'code', label: 'Mã phòng', type: 'text', required: true },
      { key: 'name', label: 'Tên phòng', type: 'text', required: true },
      {
        key: 'room_type',
        label: 'Loại phòng',
        type: 'select',
        required: true,
        defaultValue: 'standard',
        options: () => Object.entries(ROOM_TYPE_LABELS).map(([value, label]) => ({ value, label })),
      },
      { key: 'capacity', label: 'Sức chứa', type: 'number', nullable: true, min: 1, max: 500 },
    ],
    sort: byCode,
    cell: (key, row) => (key === 'room_type' ? ROOM_TYPE_LABELS[String(row.room_type)] : undefined),
  },
  {
    slug: 'lop',
    path: 'classes',
    title: 'Lớp',
    singular: 'lớp',
    refs: ['teachers', 'rooms'],
    note: 'Khối 1–5 thuộc Tiểu học, khối 6–9 thuộc THCS.',
    fields: [
      { key: 'code', label: 'Mã lớp', type: 'text', required: true, hint: 'Ví dụ 6A' },
      { key: 'name', label: 'Tên lớp', type: 'text', nullable: true, hint: 'Để trống: "Lớp 6A"' },
      gradeField,
      {
        key: 'homeroom_teacher_id',
        label: 'GV chủ nhiệm',
        type: 'select',
        nullable: true,
        emptyLabel: '— Chưa có —',
        options: teacherOptions,
      },
      {
        key: 'default_room_id',
        label: 'Phòng học',
        type: 'select',
        nullable: true,
        emptyLabel: '— Chưa có —',
        options: (refs) =>
          refs.rooms.map((r) => ({ value: String(r.id), label: `${r.code} – ${r.name}` })),
      },
      { key: 'student_count', label: 'Sĩ số', type: 'number', nullable: true, min: 1, max: 100 },
    ],
    sort: (a, b) => Number(a.grade) - Number(b.grade) || byCode(a, b),
    cell: (key, row, refs) => {
      if (key === 'homeroom_teacher_id') {
        return nameOf(refs.teachers, row.homeroom_teacher_id, (t) => t.full_name);
      }
      if (key === 'default_room_id') return nameOf(refs.rooms, row.default_room_id, (r) => r.code);
      return undefined;
    },
    extraColumns: [
      {
        key: 'level',
        label: 'Cấp',
        value: (row) => LEVEL_LABELS[(row as unknown as SchoolClass).school_level],
      },
    ],
  },
  {
    slug: 'ke-hoach-tiet',
    path: 'curriculum-plans',
    title: 'Kế hoạch tiết',
    singular: 'dòng kế hoạch',
    refs: ['subjects'],
    note: 'Số tiết/tuần của mỗi môn theo khối (CT GDPT 2018). "Tiết đôi": số cặp tiết liền nhau.',
    fields: [
      gradeField,
      { key: 'subject_id', label: 'Môn', type: 'select', required: true, options: subjectOptions },
      {
        key: 'periods_per_week',
        label: 'Số tiết/tuần',
        type: 'number',
        required: true,
        min: 0,
        max: 20,
      },
      {
        key: 'double_periods',
        label: 'Tiết đôi',
        type: 'number',
        min: 0,
        max: 10,
        defaultValue: '0',
      },
    ],
    sort: (a, b) =>
      Number(a.grade) - Number(b.grade) || Number(a.subject_id) - Number(b.subject_id),
    cell: (key, row, refs) =>
      key === 'subject_id' ? nameOf(refs.subjects, row.subject_id, (s) => s.name) : undefined,
  },
  {
    slug: 'phan-cong',
    path: 'assignments',
    title: 'Phân công',
    singular: 'phân công',
    refs: ['teachers', 'classes', 'subjects'],
    note: 'Môn do nhiều GV cùng dạy (KHTN, Lịch sử và Địa lí…): mỗi GV một dòng, ghi phân môn; tổng số tiết bằng kế hoạch. Xem tổng tiết từng GV ở mục "Định mức".',
    fields: [
      { key: 'class_id', label: 'Lớp', type: 'select', required: true, options: classOptions },
      { key: 'subject_id', label: 'Môn', type: 'select', required: true, options: subjectOptions },
      {
        key: 'teacher_id',
        label: 'Giáo viên',
        type: 'select',
        required: true,
        options: teacherOptions,
      },
      {
        key: 'periods_per_week',
        label: 'Số tiết/tuần',
        type: 'number',
        required: true,
        min: 1,
        max: 20,
      },
      {
        key: 'part_name',
        label: 'Phân môn',
        type: 'text',
        nullable: true,
        hint: 'Khi nhiều GV cùng dạy một môn, vd Vật lí – Hóa học, Sinh học',
      },
    ],
    sort: (a, b, refs) => {
      const code = (row: Row) => nameOf(refs.classes, row.class_id, (c) => c.code);
      const subject = (row: Row) => nameOf(refs.subjects, row.subject_id, (s) => s.name);
      return (
        code(a).localeCompare(code(b), 'vi', { numeric: true }) ||
        subject(a).localeCompare(subject(b), 'vi')
      );
    },
    cell: (key, row, refs) => {
      if (key === 'class_id') return nameOf(refs.classes, row.class_id, (c) => c.code);
      if (key === 'subject_id') return nameOf(refs.subjects, row.subject_id, (s) => s.name);
      if (key === 'teacher_id') {
        return nameOf(refs.teachers, row.teacher_id, (t) => `${t.full_name} (${t.code})`);
      }
      return undefined;
    },
  },
];
