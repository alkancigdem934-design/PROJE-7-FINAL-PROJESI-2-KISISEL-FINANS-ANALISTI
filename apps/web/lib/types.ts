import type { SupportedCurrency } from "@/lib/money";

export type TransactionType = "income" | "expense" | "debt_payment" | "saving";
export type RiskSeverity = "info" | "low" | "medium" | "high";
export type AnalysisStatus =
  | "queued"
  | "running"
  | "needs_input"
  | "completed"
  | "needs_review"
  | "failed"
  | "cancelled";
export type RecommendationStatus = "proposed" | "accepted" | "rejected" | "completed";

export interface ApiErrorBody {
  error: {
    code: string;
    message: string;
    request_id?: string;
    details?: unknown[];
  };
}

export interface UserProfile {
  id: string;
  email: string | null;
  display_name: string;
  preferred_currency: SupportedCurrency;
  locale: string;
  monthly_income_target_minor?: number | null;
  onboarding_completed?: boolean;
  created_at?: string;
  updated_at?: string;
}

export interface PrivacyConsentItem {
  id: string;
  consent_type: "kvkk_notice" | "ai_processing" | "analytics_optional";
  version: string;
  granted: boolean;
  granted_at?: string | null;
  revoked_at?: string | null;
}

export interface TransactionItem {
  id: string;
  type: TransactionType;
  amount_minor: number;
  currency: SupportedCurrency;
  category_slug: string;
  category_name_tr?: string | null;
  description: string;
  occurred_on: string;
  merchant?: string | null;
  source?: string;
  created_at?: string;
}

export interface CategoryBreakdownItem {
  category_slug: string;
  category_name?: string;
  category_name_tr?: string;
  total_minor?: number;
  amount_minor?: number;
  share_ratio?: string | null;
  share_of_outflow?: string | null;
  share_of_expense?: string | null;
  transaction_count?: number;
}

export interface MonthlySeriesPoint {
  month: string;
  label?: string;
  income_minor: number;
  expense_minor: number;
  debt_payment_minor?: number;
  saving_minor?: number;
  net_cashflow_minor: number;
}

export interface BudgetComparisonItem {
  id?: string;
  budget_id?: string;
  category_slug: string;
  category_name?: string;
  category_name_tr?: string;
  limit_minor: number;
  spent_minor: number;
  remaining_minor?: number;
  utilization_ratio?: string | null;
  usage_ratio?: string | null;
  status?: string;
  currency: SupportedCurrency;
}

export interface GoalProjectionItem {
  goal_id?: string;
  id?: string;
  name: string;
  target_minor: number;
  current_minor: number;
  remaining_minor?: number;
  progress_ratio?: string | null;
  currency: SupportedCurrency;
}

export interface InsightItem {
  id?: string;
  title: string;
  summary: string;
  severity?: RiskSeverity;
  metric_id?: string | null;
  is_ai_generated?: boolean;
}

export interface DashboardSummary {
  currency: SupportedCurrency;
  period_start: string;
  period_end: string;
  transaction_count: number;
  total_income_minor: number;
  total_expense_minor: number;
  total_debt_payment_minor: number;
  total_saving_minor: number;
  total_outflow_minor: number;
  net_cashflow_minor: number;
  essential_expense_minor?: number;
  discretionary_expense_minor?: number;
  savings_rate: string | null;
  debt_burden_ratio: string | null;
  debt_burden_severity: string;
  budget_utilization_ratio: string | null;
  category_breakdowns: CategoryBreakdownItem[];
  budget_variances: BudgetComparisonItem[];
  goal_projections: GoalProjectionItem[];
  has_previous_period: boolean;
  period_comparison?: Record<string, unknown> | null;
  recent_transactions: TransactionItem[];
}

export interface BudgetItem {
  id: string;
  category_id?: string;
  category_slug: string;
  category_name_tr: string;
  period_month: string;
  limit_minor: number;
  spent_minor: number;
  remaining_minor: number;
  utilization_ratio: string | null;
  status: string;
  currency: SupportedCurrency;
  alert_threshold_pct?: number;
  created_at?: string;
  updated_at?: string;
}

export interface SavingsGoalItem {
  id: string;
  name: string;
  target_minor: number;
  current_minor: number;
  remaining_minor: number;
  progress_ratio: string | null;
  monthly_contribution_minor?: number | null;
  estimated_months_to_goal?: number | null;
  currency: SupportedCurrency;
  target_date: string | null;
  status: string;
  created_at?: string;
  updated_at?: string;
}

export interface ClarificationQuestion {
  id: string;
  field?: string;
  question: string;
  hint?: string | null;
  required?: boolean;
}

export interface ExtractedTransactionDraft {
  id?: string;
  temp_id?: string;
  type: TransactionType;
  amount_minor: number;
  currency: SupportedCurrency;
  category_slug: string;
  description: string;
  occurred_on: string;
  confidence?: number | null;
  needs_review?: boolean;
}

export interface RiskFinding {
  id?: string;
  title: string;
  description: string;
  severity: RiskSeverity;
  evidence?: string | null;
  metric_id?: string | null;
}

export interface RecommendationItem {
  id: string;
  title_tr: string;
  description_tr: string;
  category_slug?: string | null;
  estimated_monthly_saving_minor?: number | null;
  currency?: SupportedCurrency;
  priority?: "low" | "medium" | "high";
  effort_level?: "low" | "medium" | "high";
  status: RecommendationStatus;
  evidence_metric_ids?: string[];
  ai_generated?: boolean;
}

export interface AgentRunRecord {
  agent_name: string;
  sequence_no?: number;
  status: string;
  provider?: string;
  model_id?: string;
  latency_ms?: number;
}

export interface AnalysisResultBlock {
  metrics_json?: Record<string, unknown>;
  summary_tr?: string;
  key_findings_json?: unknown[];
  risks_json?: unknown[];
  report_narrative_tr?: string | null;
  critic_status?: string;
  critic_notes_json?: string[];
  needs_user_review?: boolean;
  has_previous_period?: boolean;
}

export interface AnalysisJobDetail {
  id: string;
  status: AnalysisStatus;
  input_mode?: string;
  currency: SupportedCurrency;
  period_start?: string | null;
  period_end?: string | null;
  clarification_round: number;
  clarification_questions: Array<Record<string, unknown>>;
  pending_extractions: Array<Record<string, unknown>>;
  provider_used?: string | null;
  total_tokens?: number;
  estimated_cost_usd?: string;
  error_code?: string | null;
  error_message?: string | null;
  result?: AnalysisResultBlock | null;
  recommendations: RecommendationItem[];
  agent_runs: AgentRunRecord[];
  created_at: string;
  updated_at?: string;
  completed_at?: string | null;
}

export interface ImportPreviewRowServer {
  row_number?: number;
  row_index?: number;
  occurred_on?: string;
  date?: string;
  description?: string;
  amount_minor?: number | null;
  currency?: string;
  type?: string;
  category_slug?: string;
  status?: string;
  formula_sanitized?: boolean;
  sanitized?: boolean;
  error?: string | null;
  issues?: string[];
}

export interface ImportPreviewResponse {
  id: string;
  filename_sanitized: string;
  encoding: string;
  delimiter: string;
  currency: SupportedCurrency;
  status: string;
  total_rows: number;
  valid_rows: number;
  error_rows: number;
  duplicate_rows: number;
  preview_rows: ImportPreviewRowServer[];
  errors: Array<Record<string, unknown>>;
  created_at: string;
}

export interface ReportItem {
  id: string;
  job_id?: string | null;
  title_tr: string;
  period_start?: string | null;
  period_end?: string | null;
  currency: SupportedCurrency;
  file_size_bytes: number;
  status?: string;
  ai_generated?: boolean;
  disclaimer_version?: string;
  created_at: string;
}

export interface CsvImportPreviewRow {
  row_index: number;
  date: string;
  description: string;
  amount_raw: string;
  amount_minor: number | null;
  currency: SupportedCurrency;
  type: TransactionType;
  category_slug: string;
  status: "valid" | "invalid" | "duplicate";
  formula_sanitized: boolean;
  issues: string[];
}
