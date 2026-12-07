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
  semester2_start: string | null;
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
  /** Thay đổi so với TKB gốc trong tuần đang xem (null: như TKB gốc) */
  change?: WeekChange | 'away' | null;
  change_label?: string | null;
  change_note?: string | null;
}

export type WeekChange = 'moved' | 'substitute' | 'needs_substitute' | 'makeup' | 'cancelled';

export interface WeekView {
  week_start: string;
  week_end: string;
  label: string;
  prev_week: string | null;
  next_week: string | null;
  is_current: boolean;
  sources: { school_level: SchoolLevel; kind: 'weekly' | 'base' | 'none'; label: string }[];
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
  week?: WeekView | null;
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
  action: 'create' | 'update' | 'unchanged' | null;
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

// ---------- Lịch bận GV, sự kiện ----------

/** Thời gian: thứ (1 = thứ Hai … 6 = thứ Bảy), buổi, tiết, khoảng giờ; rỗng = không giới hạn. */
export interface TimeSpec {
  days?: number[];
  sessions?: ('morning' | 'afternoon')[];
  periods?: number[];
  clock_from?: string | null;
  clock_to?: string | null;
}

/** Phạm vi áp dụng: khác kiểu thì "và", cùng kiểu thì "hoặc"; rỗng = toàn trường. */
export interface ScopeSpec {
  levels?: SchoolLevel[];
  grades?: number[];
  class_ids?: number[];
  subject_ids?: number[];
  teacher_ids?: number[];
  department_ids?: number[];
  room_ids?: number[];
}

export type ScopeKind = keyof ScopeSpec;
export type Strength = 'required' | 'high' | 'medium' | 'low';
export type ApprovalStatus = 'pending' | 'approved' | 'rejected';

export interface Availability {
  id: number;
  teacher_id: number;
  teacher_code: string;
  teacher_name: string;
  source: string;
  source_label: string;
  recurrence: 'weekly' | 'dated';
  time: TimeSpec;
  date_from: string | null;
  date_to: string | null;
  strength: Strength;
  weight: number;
  reason: string | null;
  reason_hidden: boolean;
  status: ApprovalStatus;
  review_note: string | null;
  reviewed_at: string | null;
  event_id: number | null;
  summary: string;
  can_edit: boolean;
  can_review: boolean;
  created_at: string;
}

export interface SchoolEvent {
  id: number;
  title: string;
  date_from: string;
  date_to: string;
  time: TimeSpec;
  scope: ScopeSpec;
  teacher_ids: number[];
  note: string | null;
  summary: string;
  classes_text: string;
  teacher_names: string[];
  can_edit: boolean;
}

// ---------- Bộ điều kiện ----------

export interface ParamProperty {
  type?: string;
  title?: string;
  default?: unknown;
  minimum?: number;
  maximum?: number;
  enum?: string[];
  'x-labels'?: Record<string, string>;
}

export interface ConstraintType {
  code: string;
  name: string;
  description: string;
  example: string;
  params_schema: { properties?: Record<string, ParamProperty> };
  scope_kinds: ScopeKind[];
  time_mode: 'required' | 'optional' | 'none';
  strengths: Strength[];
}

export interface ConstraintSetSummary {
  id: number;
  school_year_id: number;
  name: string;
  school_level: SchoolLevel | null;
  description: string | null;
  is_template: boolean;
  include_availability: boolean;
  copied_from_id: number | null;
  constraint_count: number;
  enabled_count: number;
  pending_count: number;
  can_edit: boolean;
  created_at: string;
  updated_at: string;
}

export interface ConstraintItem {
  id: number;
  set_id: number;
  type_code: string;
  type_name: string;
  scope: ScopeSpec;
  time: TimeSpec;
  params: Record<string, unknown>;
  strength: Strength;
  strength_label: string;
  weight: number;
  valid_kind: 'year' | 'semester1' | 'semester2' | 'range';
  valid_label: string;
  valid_from: string | null;
  valid_to: string | null;
  reason: string | null;
  reason_hidden: boolean;
  reason_visibility: 'all' | 'managers';
  is_enabled: boolean;
  is_locked: boolean;
  approval_status: ApprovalStatus;
  approval_label: string;
  proposed_by_name: string | null;
  review_note: string | null;
  source: string;
  availability_id: number | null;
  sort_order: number;
  text: string;
  levels: SchoolLevel[];
  can_edit: boolean;
  can_toggle: boolean;
  can_review: boolean;
}

export interface ConstraintSetDetail extends ConstraintSetSummary {
  constraints: ConstraintItem[];
}

/** Dữ liệu gửi lên khi thêm/sửa một điều kiện */
export interface ConstraintInput {
  type_code: string;
  scope: ScopeSpec;
  time: TimeSpec;
  params: Record<string, unknown>;
  strength: Strength;
  weight: number | null;
  valid_kind: ConstraintItem['valid_kind'];
  valid_from: string | null;
  valid_to: string | null;
  reason: string | null;
  reason_visibility: 'all' | 'managers';
  is_enabled: boolean;
  is_locked: boolean;
}

export interface DescribeResult {
  text: string | null;
  errors: string[];
  levels: SchoolLevel[];
}

// ---------- Bộ xếp TKB (GĐ2 bước B) ----------

export interface SolverIssue {
  severity: 'error' | 'warning';
  message: string;
  suggestion: string;
  constraint_ids: number[];
}

export interface SolverSummary {
  lessons: number;
  classes: number;
  teachers: number;
  constraints: number;
  required: number;
  locked_cells: number;
  background: number;
}

export interface PrecheckResult {
  issues: SolverIssue[];
  summary: SolverSummary;
  can_run: boolean;
}

export interface SolverDefaults {
  time_limit: number;
  max_time_limit: number;
  levels: SchoolLevel[];
}

export interface SolverRunInput {
  set_id: number;
  levels: SchoolLevel[];
  apply_date: string;
  source_group_id?: number | null;
  time_limit: number;
  variants: number;
}

export interface SoftScore {
  constraint_id: number | null;
  text: string;
  strength: string;
  weight: number;
  percent: number;
  total: number;
  violated: number;
}

export interface VariantBrief {
  number: number;
  score: number;
  optimal: boolean;
  hard_ok: boolean;
  soft: SoftScore[];
  draft_group_id: number | null;
}

export interface ViolationCell {
  class_id: number;
  day: number;
  period_id: number;
}

export interface Violation {
  message: string;
  class_id: number | null;
  teacher_id: number | null;
  room_id: number | null;
  cells: ViolationCell[];
}

export interface DiagnosisItem {
  constraint_id: number | null;
  text: string;
  locked: boolean;
  violated: number;
  violations: Violation[];
}

export interface SolverProgress {
  fraction?: number;
  message?: string;
  elapsed?: number;
  time_limit?: number;
  solutions?: number;
  best_objective?: number | null;
  variants_done?: number;
  variants?: number;
}

export interface SolverRun {
  id: number;
  school_year_id: number;
  constraint_set_id: number | null;
  constraint_set_name: string;
  levels: SchoolLevel[];
  apply_date: string;
  mode: 'full' | 'partial';
  source_group_id: number | null;
  options: { time_limit?: number; variants?: number };
  status: 'queued' | 'running' | 'succeeded' | 'infeasible' | 'no_solution' | 'stopped' | 'failed';
  status_label: string;
  finished: boolean;
  progress: SolverProgress;
  cancel_requested: boolean;
  precheck: SolverIssue[];
  result: {
    message?: string;
    stopped?: boolean;
    stats?: { lessons: number; variables: number; constraints: number };
    summary?: SolverSummary;
    diagnosis?: { found: boolean; items: DiagnosisItem[] } | null;
  };
  error: string | null;
  created_by_name: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  variants: VariantBrief[];
  can_manage: boolean;
}

export interface SolverLookup {
  periods: PeriodView[];
  classes: { id: number; code: string; school_level: SchoolLevel; grade: number }[];
  subjects: { id: number; code: string; name: string; short_name: string | null }[];
  teachers: { id: number; code: string; name: string }[];
  rooms: { id: number; code: string; name: string }[];
}

export interface ReportItem {
  constraint_id: number | null;
  type_code: string;
  text: string;
  strength: string;
  weight: number;
  locked: boolean;
  total: number;
  violated: number;
  percent: number;
  violations: Violation[];
}

/** Một tiết đã xếp (phương án hoặc bản nháp). */
export interface PlacedEntry {
  id?: number;
  class_id: number;
  subject_id: number;
  teacher_id: number | null;
  room_id: number | null;
  day: number;
  period_id: number;
  locked: boolean;
  /** TKB tuần: tiết nghỉ (không kéo được, gạch ngang) */
  cancelled?: boolean;
  /** TKB tuần: loại thay đổi so với TKB gốc và nhãn của nó */
  change?: string | null;
  changeLabel?: string | null;
}

export interface VariantDetail {
  run_id: number;
  number: number;
  score: number;
  optimal: boolean;
  report: ReportItem[];
  entries: Omit<PlacedEntry, 'id'>[];
  draft_group_id: number | null;
  lookup: SolverLookup;
}

export interface DraftTimetableBrief {
  id: number;
  code: string;
  school_level: SchoolLevel;
  status: string;
  status_label: string;
  effective_from: string;
  note: string | null;
}

export interface DraftGroupBrief {
  group_id: number;
  timetables: DraftTimetableBrief[];
  source_run_id: number | null;
  created_at: string;
  entries: number;
  locked: number;
}

export interface DraftEntry {
  id: number;
  timetable_id: number;
  class_id: number;
  day: number;
  period_id: number;
  subject_id: number;
  teacher_id: number | null;
  room_id: number | null;
  is_locked: boolean;
}

export interface DraftGroup extends DraftGroupBrief {
  entries_list: DraftEntry[];
  lookup: SolverLookup;
  can_edit: boolean;
}

// ---------- Sửa bản nháp, duyệt TKB gốc, thông báo (GĐ2 bước C) ----------

export type TimetableStatus = 'draft' | 'pending' | 'published' | 'expired';

export interface TimetableInfo {
  id: number;
  code: string;
  school_level: SchoolLevel;
  status: TimetableStatus;
  status_label: string;
  effective_from: string;
  note: string | null;
  published_at: string | null;
  expired_at: string | null;
  approved_by_name: string | null;
  suggested_code: string | null;
}

/** Kết quả chấm bản nháp theo bộ điều kiện: đỏ = vi phạm bắt buộc, vàng = vi phạm ưu tiên. */
export interface TimetableCheck {
  constraint_set_id: number;
  constraint_set_name: string;
  hard_ok: boolean;
  hard_violations: number;
  soft_violations: number;
  score: number;
  report: ReportItem[];
  skipped: string[];
}

export interface TimetableComment {
  id: number;
  body: string;
  author_name: string | null;
  author_id: number | null;
  class_id: number | null;
  day: number | null;
  period_id: number | null;
  created_at: string;
  resolved_at: string | null;
  resolved_by_name: string | null;
}

export interface TimetableHistoryItem {
  id: number;
  action: string;
  action_label: string;
  from_status: TimetableStatus | null;
  to_status: TimetableStatus;
  actor_name: string | null;
  reason: string | null;
  created_at: string;
}

export interface EditorAbilities {
  edit: boolean;
  submit: boolean;
  request_review: boolean;
  approve: boolean;
  comment: boolean;
  resolve: boolean;
  copy_to_draft: boolean;
}

export interface TimetableEditor {
  group_id: number;
  school_year_id: number;
  levels: SchoolLevel[];
  status: TimetableStatus;
  status_label: string;
  timetables: TimetableInfo[];
  source_run_id: number | null;
  created_at: string;
  created_by_name: string | null;
  review_requested_at: string | null;
  submitted_at: string | null;
  submitted_by_name: string | null;
  return_reason: string | null;
  constraint_set_id: number | null;
  check: TimetableCheck | null;
  entries: DraftEntry[];
  lookup: SolverLookup;
  comments: TimetableComment[];
  history: TimetableHistoryItem[];
  can: EditorAbilities;
}

export interface MoveResult {
  entries: DraftEntry[];
  check: TimetableCheck | null;
  moved_to: ViolationCell;
  undo: { entry_id: number; day: number; period_id: number };
  swapped: boolean;
}

export interface ReviewGroup {
  group_id: number;
  levels: SchoolLevel[];
  codes: string[];
  status: TimetableStatus;
  status_label: string;
  effective_from: string;
  created_at: string;
  created_by_name: string | null;
  review_requested_at: string | null;
  submitted_at: string | null;
  submitted_by_name: string | null;
  return_reason: string | null;
  published_at: string | null;
  open_comments: number;
}

export interface NotificationItem {
  id: number;
  kind: string;
  title: string;
  body: string | null;
  link: string | null;
  created_at: string;
  read: boolean;
}

export interface NotificationList {
  unread: number;
  items: NotificationItem[];
}

// ---------- TKB tuần, đổi giờ, in, xuất vnEdu (GĐ2 bước D) ----------

export interface WeeklyEntry {
  id: number;
  class_id: number;
  day: number;
  period_id: number;
  subject_id: number;
  teacher_id: number | null;
  room_id: number | null;
  is_locked: boolean;
  cancelled: boolean;
  change: WeekChange | 'none';
  change_label: string;
  note: string | null;
  original_teacher_id: number | null;
  from_day: number | null;
  from_period_id: number | null;
  source: string;
}

export interface WeeklyChangeItem {
  entry_id: number | null;
  kind: WeekChange;
  label: string;
  class_id: number;
  class_code: string;
  day: number;
  period_id: number;
  slot: string;
  from_slot: string | null;
  subject_name: string;
  teacher_name: string | null;
  original_teacher_name: string | null;
  source: string;
  note: string | null;
}

export interface SwapBrief {
  id: number;
  teacher_id: number;
  teacher_name: string;
  school_level: SchoolLevel;
  week_start: string;
  week_label: string;
  status: 'draft' | 'submitted' | 'approved' | 'returned';
  status_label: string;
  ops_count: number;
  note: string | null;
  submitted_at: string | null;
  return_reason: string | null;
  applied_at: string | null;
  created_at: string;
}

export interface WeeklyData {
  school_year_id: number;
  school_level: SchoolLevel;
  week_start: string;
  week_end: string;
  week_label: string;
  prev_week: string | null;
  next_week: string | null;
  status: 'none' | 'draft' | 'published';
  status_label: string;
  weekly_id: number | null;
  bases: Record<string, string>;
  generated_at: string | null;
  generated_by_name: string | null;
  generation: {
    moved?: number;
    needs_substitute?: number;
    cancelled?: number;
    swap_requests?: number[];
    swap_conflicts?: string[];
    constraint_set?: string | null;
    auto?: boolean;
  };
  published_at: string | null;
  published_by_name: string | null;
  changed_after_publish_at: string | null;
  check: TimetableCheck | null;
  entries: WeeklyEntry[];
  changes: WeeklyChangeItem[];
  lookup: SolverLookup;
  swap_requests: SwapBrief[];
  editable_days: number[];
  can: { generate: boolean; edit: boolean; publish: boolean };
}

export interface WeeklyMoveResult {
  weekly: WeeklyData;
  moved_to: { class_id: number; day: number; period_id: number } | null;
  undo: { entry_id: number; day: number; period_id: number } | null;
  swapped: boolean;
}

export interface SwapEntry {
  id: number;
  class_id: number;
  day: number;
  period_id: number;
  subject_id: number;
  teacher_id: number | null;
  room_id: number | null;
  cancelled: boolean;
  change: WeekChange | 'none';
  by_request: boolean;
}

export interface SwapDetail extends SwapBrief {
  weekly_status: string;
  weekly_status_label: string;
  ops: { index: number; text: string; error: string | null }[];
  partners: string[];
  entries: SwapEntry[];
  lookup: SolverLookup;
  check: TimetableCheck | null;
  new_hard: string[];
  editable_days: number[];
  reviewed_by_name: string | null;
  can: { edit: boolean; submit: boolean; delete: boolean; review: boolean };
}

export interface ExportColumn {
  field: string;
  header: string;
}

export interface ExportProfileData {
  name: string;
  sheet_name: string;
  include_header: boolean;
  columns: ExportColumn[];
  day_format: string;
  period_format: string;
  date_format: string;
  include_cancelled: boolean;
  class_codes: Record<string, string>;
  teacher_codes: Record<string, string>;
  subject_codes: Record<string, string>;
}

export interface ExportProfile extends ExportProfileData {
  id: number;
  is_default: boolean;
  updated_at: string | null;
}

export interface ExportOption {
  value: string;
  label: string;
  hint: string | null;
}

export interface ExportMeta {
  fields: ExportOption[];
  day_formats: ExportOption[];
  period_formats: ExportOption[];
  date_formats: ExportOption[];
  default_columns: ExportColumn[];
}

export interface ExportPreview {
  week_start: string;
  week_label: string;
  headers: string[];
  rows: (string | number | null)[][];
  total_rows: number;
  warnings: string[];
  file_name: string;
}

export interface PrintEntry {
  school_level: SchoolLevel;
  class_id: number;
  day: number;
  period_id: number;
  subject_id: number;
  teacher_id: number | null;
  room_id: number | null;
  change: WeekChange | null;
  change_label: string | null;
  change_note: string | null;
  original_teacher_id: number | null;
}

export interface PrintData {
  school_year_name: string;
  levels: SchoolLevel[];
  draft: boolean;
  week: WeekView;
  week_dates: Record<string, string>;
  lookup: SolverLookup;
  classes: {
    id: number;
    code: string;
    name: string;
    school_level: SchoolLevel;
    homeroom_name: string | null;
  }[];
  entries: PrintEntry[];
}
