import type {
  CheckResult,
  Endpoint,
  EndpointInput,
  EndpointOverviewItem,
  EndpointStats,
  Incident,
  NotificationLog,
  NotificationStatus,
  Page,
  RangePreset,
  Summary,
  Timeseries,
  TokenResponse,
  User,
} from "../types";
import { http } from "./http";

type Params = Record<string, string | number | boolean | undefined | null>;

function clean(params: Params): Record<string, string | number | boolean> {
  const out: Record<string, string | number | boolean> = {};
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== "") out[k] = v;
  }
  return out;
}

export const authApi = {
  register: (email: string, password: string, full_name?: string) =>
    http.post<User>("/auth/register", { email, password, full_name: full_name || null }).then((r) => r.data),
  login: (email: string, password: string) =>
    http.post<TokenResponse>("/auth/login", { email, password }).then((r) => r.data),
};

export const userApi = {
  me: () => http.get<User>("/users/me").then((r) => r.data),
  update: (body: Partial<Pick<User, "full_name" | "alert_email" | "email_alerts_enabled">>) =>
    http.patch<User>("/users/me", body).then((r) => r.data),
  changePassword: (current_password: string, new_password: string) =>
    http.post("/users/me/password", { current_password, new_password }).then(() => undefined),
};

export interface EndpointListParams {
  page?: number;
  page_size?: number;
  search?: string;
  status?: string;
  sort_by?: string;
  order?: "asc" | "desc";
}

export const endpointApi = {
  list: (params: EndpointListParams = {}) =>
    http.get<Page<Endpoint>>("/endpoints", { params: clean({ ...params }) }).then((r) => r.data),
  get: (id: number) => http.get<Endpoint>(`/endpoints/${id}`).then((r) => r.data),
  create: (body: EndpointInput) => http.post<Endpoint>("/endpoints", body).then((r) => r.data),
  update: (id: number, body: Partial<EndpointInput>) =>
    http.patch<Endpoint>(`/endpoints/${id}`, body).then((r) => r.data),
  remove: (id: number) => http.delete(`/endpoints/${id}`).then(() => undefined),
  pause: (id: number) => http.post<Endpoint>(`/endpoints/${id}/pause`).then((r) => r.data),
  resume: (id: number) => http.post<Endpoint>(`/endpoints/${id}/resume`).then((r) => r.data),
  checkNow: (id: number) => http.post<{ message: string }>(`/endpoints/${id}/check`).then((r) => r.data),
  results: (
    id: number,
    params: { page?: number; page_size?: number; success?: boolean; range?: RangePreset } = {},
  ) => http.get<Page<CheckResult>>(`/endpoints/${id}/results`, { params: clean({ ...params }) }).then((r) => r.data),
  stats: (id: number, range: RangePreset) =>
    http.get<EndpointStats>(`/endpoints/${id}/stats`, { params: { range } }).then((r) => r.data),
};

export const incidentApi = {
  list: (params: { page?: number; page_size?: number; status?: string; endpoint_id?: number } = {}) =>
    http.get<Page<Incident>>("/incidents", { params: clean({ ...params }) }).then((r) => r.data),
};

export const analyticsApi = {
  summary: (range: RangePreset) =>
    http.get<Summary>("/analytics/summary", { params: { range } }).then((r) => r.data),
  timeseries: (range: RangePreset, endpointId?: number) =>
    http
      .get<Timeseries>("/analytics/timeseries", { params: clean({ range, endpoint_id: endpointId }) })
      .then((r) => r.data),
  overview: (range: RangePreset) =>
    http.get<EndpointOverviewItem[]>("/analytics/endpoints", { params: { range } }).then((r) => r.data),
};

export const notificationApi = {
  status: () => http.get<NotificationStatus>("/notifications/status").then((r) => r.data),
  logs: (page = 1, page_size = 10) =>
    http.get<Page<NotificationLog>>("/notifications/logs", { params: { page, page_size } }).then((r) => r.data),
  sendTest: () =>
    http.post<{ status: string; detail: string | null }>("/notifications/test").then((r) => r.data),
};
