/** Kiểu dữ liệu trả về từ API backend (khớp với schema Pydantic). */

export type SchoolLevel = 'primary' | 'secondary';

export interface RoleOut {
  code: string;
  label: string;
  school_level: SchoolLevel | null;
}

export interface Me {
  id: number;
  username: string;
  full_name: string;
  must_change_password: boolean;
  roles: RoleOut[];
  permissions: string[];
  writable_levels: SchoolLevel[];
  teacher: { id: number; code: string; full_name: string } | null;
  school_year: { id: number; code: string; name: string } | null;
  homeroom_class_ids: number[];
}

export interface SchoolYear {
  id: number;
  code: string;
  name: string;
  start_date: string;
  end_date: string;
  is_current: boolean;
}

// ---------- TKB ----------

export interface PeriodView {
  id: number;
  school_level: SchoolLevel;
  session: 'morning' | 'afternoon';
  period_number: number;
  start_time: string;
  end_time: string;
}

export interface EntryView {
  day: number;
  period_id: number;
  subject_code: string;
  subject_name: string;
  subject_short: string;
  class_id: number | null;
  class_code: string | null;
  teacher_id: number | null;
  teacher_name: string | null;
  room_code: string | null;
  room_name: string | null;
}

export interface TimetableView {
  kind: 'class' | 'teacher' | 'room';
  target_id: number;
  title: string;
  subtitle: string | null;
  school_year_name: string;
  timetables: { id: number; code: string; school_level: SchoolLevel; effective_from: string }[];
  periods: PeriodView[];
  entries: EntryView[];
  public_path: string | null;
}

export interface BaseTimetable {
  id: number;
  school_level: SchoolLevel;
  code: string;
  effective_from: string;
  status: 'draft' | 'pending' | 'published' | 'expired';
  note: string | null;
  published_at: string | null;
  expired_at: string | null;
}

// ---------- Danh mục ----------

export interface Period {
  id: number;
  school_level: SchoolLevel;
  session: 'morning' | 'afternoon';
  period_number: number;
  start_time: string;
  end_time: string;
  duration_minutes: number;
  warning: string | null;
}

export interface Department {
  id: number;
  code: string;
  name: string;
}

export interface Teacher {
  id: number;
  code: string;
  full_name: string;
  department_id: number | null;
  is_department_head: boolean;
  weekly_quota: number;
  phone: string | null;
  teaches_primary: boolean;
  teaches_secondary: boolean;
  has_account: boolean;
}

export interface Subject {
  id: number;
  code: string;
  name: string;
  short_name: string;
  school_level: SchoolLevel | null;
  required_room_type: string | null;
  is_fixed_activity: boolean;
}

export interface Room {
  id: number;
  code: string;
  name: string;
  room_type: string;
  capacity: number | null;
}

export interface SchoolClass {
  id: number;
  code: string;
  name: string;
  grade: number;
  school_level: SchoolLevel;
  homeroom_teacher_id: number | null;
  default_room_id: number | null;
  student_count: number | null;
}

export interface AssignmentWarnings {
  teachers: {
    teacher_id: number;
    code: string;
    full_name: string;
    quota: number;
    assigned: number;
    status: 'under' | 'over' | 'ok';
    message: string | null;
  }[];
  classes: { class_id: number; class_code: string; subject_code: string; message: string }[];
}

// ---------- Nhập Excel ----------

export interface PreviewRow {
  row: number;
  values: (string | null)[];
  action: 'create' | 'update' | null;
  errors: string[];
  warnings: string[];
}

export interface PreviewSheet {
  name: string;
  headers: string[];
  rows: PreviewRow[];
  total_rows: number;
  create_count: number;
  update_count: number;
  error_rows: number;
  sheet_errors: string[];
}

export interface Issue {
  sheet: string;
  row: number;
  column: string | null;
  message: string;
  severity: 'error' | 'warning';
}

export interface ImportPreview {
  batch_id: number;
  kind: string;
  file_name: string | null;
  sheets: PreviewSheet[];
  general: Issue[];
  errors: Issue[];
  warnings: Issue[];
  error_row_count: number;
  can_commit: boolean;
  summary: Record<string, unknown>;
}

export interface ImportCommit {
  batch_id: number;
  counts: Record<string, Record<string, number>>;
  message: string;
}

// ---------- Tài khoản ----------

export interface RoleAssign {
  code: 'admin' | 'principal' | 'vice_principal';
  school_level: SchoolLevel | null;
}

export interface UserOut {
  id: number;
  username: string;
  full_name: string;
  is_active: boolean;
  must_change_password: boolean;
  is_locked: boolean;
  locked_until: string | null;
  last_login_at: string | null;
  roles: RoleAssign[];
  teacher: { id: number; code: string; full_name: string } | null;
  created_at: string;
}

export interface Credential {
  user_id: number;
  username: string;
  full_name: string;
  teacher_code: string | null;
  temp_password: string;
}

export interface BulkItem {
  teacher_id: number;
  teacher_code: string;
  full_name: string;
  username: string;
  problem: string | null;
}

// ---------- Link lớp, nhật ký ----------

export interface ClassLink {
  class_id: number;
  class_code: string;
  class_name: string;
  grade: number;
  school_level: SchoolLevel;
  homeroom_name: string | null;
  path: string | null;
  created_at: string | null;
}

export interface AuditItem {
  id: number;
  occurred_at: string;
  actor_id: number | null;
  actor_name: string | null;
  actor_username: string | null;
  action: string;
  entity_type: string;
  entity_id: string | null;
  before: Record<string, unknown> | null;
  after: Record<string, unknown> | null;
  note: string | null;
  ip_address: string | null;
}

export interface AuditPage {
  items: AuditItem[];
  total: number;
  page: number;
  page_size: number;
}
