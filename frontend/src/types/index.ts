export interface ApiResponse<T> {
  code: number;
  message: string;
  data: T;
}

export interface PaginatedData<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export type UserRole = "operator" | "approver" | "admin";

export interface UserInfo {
  id: string;
  username: string;
  full_name: string;
  role: UserRole;
  dept_id: string;
  dept_name: string;
  email?: string | null;
  is_active: boolean;
}

export interface LoginResponseData {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: UserInfo;
}

export interface ContractQuotaSnapshot {
  contract_id: string;
  contract_no: string;
  contract_type: "sales" | "purchase";
  total_amount: string;
  used_amount: string;
  remaining_amount: string;
  max_order_count: number;
  used_order_count: number;
  remaining_order_count: number;
}

export interface Contract {
  id: string;
  contract_no: string;
  contract_type: "sales" | "purchase";
  dept_id: string;
  dept_name: string;
  counterparty: string;
  project_name: string;
  delivery_address: string;
  contact_name?: string | null;
  contact_phone?: string | null;
  total_amount: string;
  used_amount: string;
  remaining_amount: string;
  max_order_count: number;
  used_order_count: number;
  remaining_order_count: number;
  status: string;
  signed_date?: string | null;
  expiry_date?: string | null;
}

export interface Material {
  id: string;
  std_code: string;
  std_name: string;
  spec: string;
  unit: string;
  category?: string | null;
  aliases: string[];
  fair_price: string;
  price_tolerance_pct: string;
  is_active: boolean;
}

export interface SourceBbox {
  page_idx: number;
  bbox: number[];
}

export interface OrderItem {
  id: string;
  line_no: number;
  material_id?: string | null;
  std_code?: string | null;
  std_name?: string | null;
  spec?: string | null;
  raw_material_text?: string | null;
  is_corrected: boolean;
  quantity: string;
  unit: string;
  tax_price?: string | null;
  line_amount: string;
  source_bbox?: SourceBbox | null;
  warnings: string[];
}

export interface FieldWarning {
  field: string;
  line_no?: number;
  level: "error" | "warning";
  code: string;
  message: string;
}

export interface OrderSummary {
  id: string;
  order_no?: string | null;
  order_type: "sales" | "purchase";
  status: string;
  biz_name: string;
  purchase_mode: string;
  biz_tag: string;
  creator_id: string;
  operator_name: string;
  dept_id: string;
  dept_name: string;
  contract_id?: string | null;
  contract_no?: string | null;
  counterparty?: string | null;
  project_name?: string | null;
  delivery_address?: string | null;
  contact_name?: string | null;
  contact_phone?: string | null;
  delivery_date?: string | null;
  total_amount: string;
  is_over_quota: boolean;
  over_quota_amount: string;
  over_quota_reason?: string | null;
  missing_fields: string[];
  field_warnings: FieldWarning[];
  source_type: "chat" | "ocr" | "excel" | "manual";
  reviewer_name?: string | null;
  review_comment?: string | null;
  reviewed_at?: string | null;
  submitted_at?: string | null;
  created_at: string;
  updated_at: string;
}

export interface AuditLog {
  id: string;
  operator_id: string;
  operator_name: string;
  dept_id: string;
  action: string;
  raw_input_text?: string | null;
  file_sha256?: string | null;
  target_order_id?: string | null;
  target_order_no?: string | null;
  over_quota_flag: boolean;
  detail: Record<string, unknown>;
  created_at: string;
}

export interface OrderDetail extends OrderSummary {
  remark?: string | null;
  items: OrderItem[];
  contract_quota?: ContractQuotaSnapshot | null;
  audit_logs: AuditLog[];
}

export interface ChatMessage {
  id: string;
  session_id: string;
  role: "user" | "assistant" | "system";
  content: string;
  metadata_json: Record<string, unknown>;
  created_at: string;
}

export interface ChatSession {
  id: string;
  user_id: string;
  dept_id: string;
  title: string;
  draft_order_id?: string | null;
  status: string;
  created_at: string;
  updated_at: string;
  messages: ChatMessage[];
  draft?: OrderDetail | null;
}

export interface ChatTurnResponse {
  session: ChatSession;
  assistant_message: ChatMessage;
  draft: OrderDetail;
}

export interface OcrBboxBlock {
  page_idx: number;
  bbox: number[];
  text: string;
  block_type: string;
  field_hint?: string | null;
}

export interface OcrExtractedItem {
  line_no: number;
  std_code?: string | null;
  std_name?: string | null;
  spec?: string | null;
  raw_material_text?: string | null;
  is_corrected: boolean;
  quantity: string;
  unit: string;
  tax_price?: string | null;
  line_amount: string;
  source_bbox?: SourceBbox | null;
  warnings: string[];
}

export interface OcrExtractedResult {
  contract_no?: string | null;
  order_type?: string | null;
  counterparty?: string | null;
  project_name?: string | null;
  delivery_address?: string | null;
  delivery_date?: string | null;
  total_amount: string;
  is_over_quota: boolean;
  over_quota_amount: string;
  items: OcrExtractedItem[];
  blocks: OcrBboxBlock[];
  anomalies: string[];
  vlm_notes: string[];
}

export interface OcrTask {
  id: string;
  task_type: string;
  status: string;
  original_filename: string;
  storage_object_key: string;
  file_sha256: string;
  mime_type?: string | null;
  file_size: number;
  vlm_fallback_used: boolean;
  image_url?: string | null;
  blocks: OcrBboxBlock[];
  extracted_result?: OcrExtractedResult | null;
  error_message?: string | null;
  target_order_id?: string | null;
  created_at: string;
  updated_at: string;
}

export interface BatchRowResult {
  row_id: number;
  row_number: number;
  status: "valid" | "warning" | "error" | "submitted";
  can_submit: boolean;
  contract_no?: string | null;
  order_type?: string | null;
  project_name?: string | null;
  counterparty?: string | null;
  raw_material_text?: string | null;
  std_code?: string | null;
  std_name?: string | null;
  is_corrected: boolean;
  quantity?: string | null;
  unit?: string | null;
  tax_price?: string | null;
  line_amount: string;
  delivery_date?: string | null;
  is_over_quota: boolean;
  over_quota_amount: string;
  over_quota_reason?: string | null;
  remark?: string | null;
  errors: string[];
  warnings: string[];
  submitted_order_id?: string | null;
  submitted_order_no?: string | null;
  order_status?: string | null;
}

export interface BatchSummary {
  total_rows: number;
  valid_rows: number;
  warning_rows: number;
  error_rows: number;
  submitted_rows: number;
}

export interface BatchTaskResponse {
  batch_id: string;
  status: string;
  original_filename: string;
  file_sha256: string;
  summary: BatchSummary;
  rows: BatchRowResult[];
  created_at: string;
  updated_at: string;
}

export interface DraftItemPatch {
  std_code?: string | null;
  raw_material_text?: string | null;
  quantity?: number | null;
  unit?: string;
  tax_price?: number | null;
  source_bbox?: SourceBbox | null;
}

export interface DraftUpdateRequest {
  contract_no?: string | null;
  delivery_date?: string | null;
  delivery_address?: string | null;
  contact_name?: string | null;
  contact_phone?: string | null;
  over_quota_reason?: string | null;
  remark?: string | null;
  items?: DraftItemPatch[];
}

export interface SystemConfigItem {
  id?: string | null;
  config_key: string;
  config_value: Record<string, unknown>;
  category: string;
  description?: string | null;
  updated_at?: string | null;
}

export interface DemoResetResponse {
  contracts_count: number;
  materials_count: number;
  orders_count: number;
  configs_count: number;
  reset_at: string;
}
