export type HttpMethod = "GET" | "POST" | "PUT" | "PATCH" | "DELETE" | "HEAD" | "OPTIONS";
export const HTTP_METHODS: HttpMethod[] = ["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"];
export const BODY_METHODS: HttpMethod[] = ["POST", "PUT", "PATCH", "DELETE"];

export type EndpointStatus = "up" | "down" | "unknown" | "paused";
export type RangePreset = "1h" | "6h" | "24h" | "7d" | "30d" | "90d";
export const RANGE_PRESETS: RangePreset[] = ["1h", "6h", "24h", "7d", "30d", "90d"];

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  pages: number;
}

export interface User {
  id: number;
  email: string;
  full_name: string | null;
  is_active: boolean;
  alert_email: string | null;
  email_alerts_enabled: boolean;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user?: User | null;
}

export interface Endpoint {
  id: number;
  name: string;
  url: string;
  method: HttpMethod;
  interval_seconds: number;
  timeout_seconds: number;
  expected_status: string;
  headers: Record<string, string>;
  request_body: string | null;
  tags: string[];
  failure_threshold: number;
  is_paused: boolean;
  status: EndpointStatus;
  consecutive_failures: number;
  last_checked_at: string | null;
  next_check_at: string | null;
  last_status_code: number | null;
  last_response_time_ms: number | null;
  created_at: string;
  updated_at: string;
}

export interface EndpointInput {
  name: string;
  url: string;
  method: HttpMethod;
  interval_seconds: number;
  timeout_seconds: number;
  expected_status: string;
  headers: Record<string, string>;
  request_body: string | null;
  tags: string[];
  failure_threshold: number;
}

export interface CheckResult {
  id: number;
  endpoint_id: number;
  checked_at: string;
  success: boolean;
  status_code: number | null;
  response_time_ms: number | null;
  error_type: string | null;
  error_message: string | null;
}

export interface Incident {
  id: number;
  endpoint_id: number;
  endpoint_name: string;
  endpoint_url: string;
  status: "open" | "resolved";
  started_at: string;
  resolved_at: string | null;
  duration_seconds: number;
  failure_reason: string | null;
  error_type: string | null;
  last_status_code: number | null;
  failed_checks: number;
}

export interface Summary {
  range_start: string;
  range_end: string;
  total_endpoints: number;
  healthy_endpoints: number;
  unhealthy_endpoints: number;
  paused_endpoints: number;
  unknown_endpoints: number;
  uptime_percentage: number | null;
  average_response_time_ms: number | null;
  total_checks: number;
  failed_checks: number;
  open_incidents: number;
  incidents_in_range: number;
}

export interface TimeseriesPoint {
  timestamp: string;
  checks: number;
  failures: number;
  uptime_percentage: number;
  avg_response_time_ms: number | null;
}

export interface Timeseries {
  range_start: string;
  range_end: string;
  bucket_seconds: number;
  points: TimeseriesPoint[];
}

export interface EndpointOverviewItem {
  id: number;
  name: string;
  url: string;
  method: string;
  status: EndpointStatus;
  is_paused: boolean;
  uptime_percentage: number | null;
  avg_response_time_ms: number | null;
  checks: number;
  last_checked_at: string | null;
  last_status_code: number | null;
  last_response_time_ms: number | null;
}

export interface EndpointStats {
  endpoint_id: number;
  range_start: string;
  range_end: string;
  total_checks: number;
  failed_checks: number;
  uptime_percentage: number | null;
  avg_response_time_ms: number | null;
  min_response_time_ms: number | null;
  max_response_time_ms: number | null;
  p95_response_time_ms: number | null;
  incidents: number;
}

export interface NotificationStatus {
  smtp_configured: boolean;
  recipient: string;
}

export interface NotificationLog {
  id: number;
  endpoint_id: number | null;
  incident_id: number | null;
  endpoint_name: string | null;
  event: string;
  recipient: string | null;
  status: string;
  error: string | null;
  created_at: string;
}

export interface FieldError {
  field: string;
  message: string;
}

export interface ApiErrorBody {
  error: { code: string; message: string; details?: unknown; request_id?: string | null };
}
