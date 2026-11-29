import { requestClient } from '#/api/request';

export interface GeoPage<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface GeoBrand {
  id: string;
  tenant_id: string;
  name: string;
  website_url?: string | null;
  industry?: string | null;
  description?: string | null;
  aliases: string[];
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface GeoCompetitor {
  id: string;
  brand_id: string;
  name: string;
  website_url?: string | null;
  description?: string | null;
  is_active: boolean;
}

export interface GeoPrompt {
  id: string;
  brand_id: string;
  prompt_text: string;
  topic?: string | null;
  intent: string;
  locale: string;
  country_code: string;
  frequency_hours: number;
  is_enabled: boolean;
}

export interface GeoProviderConnection {
  id: string;
  provider_code: string;
  model_name: string;
  display_name: string;
  api_key_hint: string;
  is_enabled: boolean;
  last_test_status?: string | null;
}

export interface GeoMonitoringRun {
  id: string;
  brand_id: string;
  status: string;
  prompt_count: number;
  provider_count: number;
  total_queries: number;
  completed_queries: number;
  failed_queries: number;
  estimated_cost_usd: string;
  created_at: string;
}

export interface GeoDashboard {
  brand_count: number;
  competitor_count: number;
  active_prompt_count: number;
  enabled_provider_count: number;
  run_count: number;
  answer_count: number;
  brand_mention_rate: number;
  latest_run?: GeoMonitoringRun | null;
}

export function readGeoDashboardApi() {
  return requestClient.get<GeoDashboard>('/geo/dashboard');
}

export function listGeoBrandsApi(params: { keyword?: string; page?: number; page_size?: number } = {}) {
  return requestClient.get<GeoPage<GeoBrand>>('/geo/brands', { params });
}

export function listGeoCompetitorsApi(params: { keyword?: string; brand_id?: string; page?: number; page_size?: number } = {}) {
  return requestClient.get<GeoPage<GeoCompetitor>>('/geo/competitors', { params });
}

export function listGeoPromptsApi(params: { keyword?: string; brand_id?: string; page?: number; page_size?: number } = {}) {
  return requestClient.get<GeoPage<GeoPrompt>>('/geo/prompts', { params });
}

export function listGeoProvidersApi(params: { page?: number; page_size?: number } = {}) {
  return requestClient.get<GeoPage<GeoProviderConnection>>('/geo/providers', { params });
}

export function listGeoRunsApi(params: { brand_id?: string; status?: string; page?: number; page_size?: number } = {}) {
  return requestClient.get<GeoPage<GeoMonitoringRun>>('/geo/runs', { params });
}
