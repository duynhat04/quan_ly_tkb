import type { SchoolLevel } from '../api/types.ts';

export const LEVEL_LABELS: Record<SchoolLevel, string> = {
  primary: 'Tiểu học',
  secondary: 'THCS',
};

export const LEVEL_SHORT: Record<SchoolLevel, string> = {
  primary: 'TH',
  secondary: 'THCS',
};

export const SESSION_LABELS: Record<string, string> = {
  morning: 'Sáng',
  afternoon: 'Chiều',
};

export const DAYS = [1, 2, 3, 4, 5, 6] as const;

export const DAY_LABELS: Record<number, string> = {
  1: 'Thứ 2',
  2: 'Thứ 3',
  3: 'Thứ 4',
  4: 'Thứ 5',
  5: 'Thứ 6',
  6: 'Thứ 7',
};

export const DAY_SHORT: Record<number, string> = {
  1: 'T2',
  2: 'T3',
  3: 'T4',
  4: 'T5',
  5: 'T6',
  6: 'T7',
};

export const ROOM_TYPE_LABELS: Record<string, string> = {
  standard: 'Phòng học thường',
  computer: 'Phòng Tin học',
  science_lab: 'Phòng thí nghiệm',
  language: 'Phòng Ngoại ngữ',
  music: 'Phòng Âm nhạc',
  art: 'Phòng Mỹ thuật',
  sport: 'Sân/Nhà thể chất',
};

export const TIMETABLE_STATUS_LABELS: Record<string, string> = {
  draft: 'Bản nháp',
  pending: 'Chờ duyệt',
  published: 'Đã ban hành',
  expired: 'Hết hiệu lực',
};

export const ROLE_LABELS: Record<string, string> = {
  admin: 'Quản trị',
  principal: 'Hiệu trưởng',
  vice_principal: 'Phó Hiệu trưởng',
  dept_head: 'Tổ trưởng',
  teacher: 'Giáo viên',
  homeroom_teacher: 'GV chủ nhiệm',
};

export const AUDIT_ACTION_LABELS: Record<string, string> = {
  create: 'Tạo mới',
  update: 'Sửa',
  delete: 'Xóa',
  login: 'Đăng nhập',
  login_failed: 'Đăng nhập sai',
  login_blocked: 'Đăng nhập khi đang bị khóa',
  logout: 'Đăng xuất',
  change_password: 'Đổi mật khẩu',
  reset_password: 'Đặt lại mật khẩu',
  unlock: 'Mở khóa',
  import: 'Nhập Excel',
  import_create: 'Nhập Excel – thêm',
  import_update: 'Nhập Excel – cập nhật',
  publish: 'Ban hành',
  expire: 'Hết hiệu lực',
  rotate_link: 'Đổi link',
  set_current: 'Đặt năm học hiện hành',
  import_delete: 'Nhập Excel – xóa',
  approve: 'Duyệt',
  reject: 'Từ chối',
  propose: 'Đề xuất',
  enable: 'Bật',
  disable: 'Tắt',
  copy: 'Sao chép',
  create_template: 'Tạo bộ mẫu',
  cancel: 'Dừng',
  lock: 'Khóa ô',
  create_draft: 'Tạo bản nháp',
  move: 'Đổi ô',
  request_review: 'Mời góp ý',
  submit: 'Trình duyệt',
  return: 'Trả lại',
  comment: 'Góp ý',
  resolve_comment: 'Đánh dấu góp ý đã xử lý',
  reopen_comment: 'Mở lại góp ý',
  generate: 'Tạo TKB tuần',
  undo: 'Hoàn tác',
};

export const ENTITY_LABELS: Record<string, string> = {
  user: 'Tài khoản',
  users: 'Tài khoản',
  school_year: 'Năm học',
  school_years: 'Năm học',
  periods: 'Khung tiết',
  departments: 'Tổ chuyên môn',
  teachers: 'Giáo viên',
  subjects: 'Môn học',
  rooms: 'Phòng',
  classes: 'Lớp',
  curriculum_plans: 'Kế hoạch tiết',
  teaching_assignments: 'Phân công',
  class_public_link: 'Link lớp',
  class_public_links: 'Link lớp',
  base_timetable: 'TKB gốc',
  base_timetables: 'TKB gốc',
  import_batch: 'Lần nhập Excel',
  teacher_availability: 'Lịch bận GV',
  school_event: 'Sự kiện của trường',
  constraint_set: 'Bộ điều kiện',
  constraint: 'Điều kiện xếp TKB',
  solver_run: 'Lượt xếp TKB',
  weekly_timetable: 'TKB tuần',
  swap_request: 'Đề nghị đổi giờ',
  export_profile: 'Cấu hình xuất vnEdu',
};

export function levelLabel(level: string | null | undefined): string {
  if (!level) return 'Cả hai cấp';
  return LEVEL_LABELS[level as SchoolLevel] ?? level;
}

/** Thời lượng tiết theo cấp (dùng để gợi ý khi nhập khung tiết) */
export const PERIOD_MINUTES: Record<SchoolLevel, number> = {
  primary: 35,
  secondary: 45,
};

export const STRENGTH_LABELS: Record<string, string> = {
  required: 'Bắt buộc',
  high: 'Ưu tiên cao',
  medium: 'Ưu tiên trung bình',
  low: 'Ưu tiên thấp',
};

/** Trọng số mặc định của mức ưu tiên */
export const DEFAULT_WEIGHTS: Record<string, number> = { high: 100, medium: 30, low: 10 };

export const AVAILABILITY_SOURCE_LABELS: Record<string, string> = {
  fixed_duty: 'Việc cố định (dạy hai cấp, kiêm nhiệm…)',
  official_trip: 'Công tác, họp, tập huấn',
  school_event: 'Sự kiện của trường',
  preference: 'Nguyện vọng cá nhân',
  priority_regime: 'Chế độ ưu tiên (mang thai, nuôi con nhỏ…)',
};

export const APPROVAL_LABELS: Record<string, string> = {
  pending: 'Chờ duyệt',
  approved: 'Đã duyệt',
  rejected: 'Từ chối',
};

export const APPROVAL_TONE = { pending: 'amber', approved: 'green', rejected: 'red' } as const;

export const VALIDITY_LABELS: Record<string, string> = {
  year: 'Cả năm học',
  semester1: 'Học kỳ I',
  semester2: 'Học kỳ II',
  range: 'Khoảng ngày',
};

export const SCOPE_KIND_LABELS: Record<string, string> = {
  levels: 'Cấp',
  grades: 'Khối',
  class_ids: 'Lớp',
  subject_ids: 'Môn',
  teacher_ids: 'Giáo viên',
  department_ids: 'Tổ chuyên môn',
  room_ids: 'Phòng',
};

export const TIMETABLE_STATUS_TONE = {
  draft: 'slate',
  pending: 'amber',
  published: 'green',
  expired: 'slate',
} as const;

export const RUN_STATUS_TONE = {
  queued: 'slate',
  running: 'blue',
  succeeded: 'green',
  infeasible: 'red',
  no_solution: 'amber',
  stopped: 'slate',
  failed: 'red',
} as const;
