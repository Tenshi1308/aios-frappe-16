export interface SessionContext {
  user: string;
  full_name: string | null;
  roles: string[];
  aios_persona: string | null;
  aios_status: string | null;
  aios_company_name: string | null;
  company: string | null;
  csrf_token: string;
}

export interface BranchWorker {
  key: string;
  jobRole: string;
  exampleQuestions: string[];
}

export interface Branch {
  key: string;
  name: string;
  description: string;
  tagline: string;
  workers: BranchWorker[];
  /** Status aktivasi cabang untuk site ini (AIOS Branch Activation). */
  enabled: boolean;
}

export interface ContextUsageStats {
  total: number;
  limit: number;
  percent: number;
  system: number;
  tools: number;
  messages: number;
  compacted: boolean;
}

export interface ConversationItem {
  id: string;
  title: string;
  updatedAt: string;
  isPinned?: boolean;
  isArchived?: boolean;
}

export interface FileEntry {
  file_id?: string;
  conversation_id: string;
  conversation_title: string;
  branch: string;
  file_name: string;
  file_url: string;
  file_size: number;
  format: string;
  creation: string;
  message_role?: string;
}

export type HandoffMode = 'confirm' | 'auto';
export type ChatTurnOutcome = 'ok' | 'error' | 'stopped';
export type SettingsTabId =
  | 'general'
  | 'design'
  | 'conversation'
  | 'connector'
  | 'personalization'
  | 'pet'
  | 'receivers'
  | 'staff'
  | 'proactive';

export interface ConversationSettingsData {
  handoff_mode: {
    value: HandoffMode;
    options: HandoffMode[];
  };
}

export interface HandoffEvent {
  type: 'handoff';
  from_branch: string;
  from_branch_name: string;
  to_branch: string;
  to_branch_name: string;
  reason: string;
  handoff_prompt: string;
  query: string;
  auto_send: boolean;
  referral_summary: string;
  file_ids: string[];
  source_conversation_id: string;
  handoff_token?: string;
}

export interface ConversationReferral {
  fromBranchName: string;
  reason: string;
  originalQuery?: string;
  summary?: string;
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'agent';
  text: string;
  /** Monolog berpikir model (sesi-only, tidak disimpan ke AIOS Message). */
  thinking?: string;
  /** performance.now() saat blok berpikir pertama kali mulai masuk. */
  thinkingStartedAt?: number;
  /** Durasi fase berpikir (ms) untuk metadata header disclosure. */
  thinkingDurationMs?: number;
  /** True saat jawaban masih di-stream; blok trace tampil live di atas bubble. */
  live?: boolean;
  /** True saat jawaban dihentikan oleh pengguna sebelum selesai. */
  stopped?: boolean;
  /** True saat turn berakhir dengan error jaringan/server/stream kosong. */
  error?: boolean;
  steps?: TraceEvent[];
  /** performance.now() saat tiap event trace diterima klien (durasi per item). */
  stepTimes?: number[];
  /** performance.now() saat turn dimulai (header "Working for …"). */
  startedAt?: number;
  tokens?: number;
  durationMs?: number;
  artifacts?: ArtifactEvent[];
  handoff?: HandoffEvent;
  handoffAccepted?: boolean;
}

/** Cermin payload event trace di `aios_v1/shared/trace_events.py` (dokumen docs/02 §3.1). */
export type TraceEvent =
  | { type: 'trace_delegate_start'; from: string; to: string; instruction: string; branch: string }
  | {
      type: 'trace_subagent_prompt';
      agent: string;
      system_prompt_summary: string;
      task_prompt: string;
      branch: string;
    }
  | {
      type: 'trace_subagent_tool';
      agent: string;
      tool: string;
      args: Record<string, unknown>;
      branch: string;
    }
  | {
      type: 'trace_subagent_result';
      agent: string;
      status: string;
      summary: string;
      usage: Record<string, unknown>;
      duration_ms: number;
      branch: string;
    }
  | { type: 'trace_cross_branch'; from_branch?: string; to_branch?: string; payload?: unknown; result?: unknown };

export interface ApprovalCardArtifact {
  type: 'APPROVAL_CARD';
  draft_id: string;
  action_type: string;
  doctype: string;
  branch: string;
}

export interface FileArtifact {
  type: 'FILE';
  file_id?: string;
  file_name: string;
  file_url: string;
  format: string;
  size: number;
  conversation_id: string;
}

export type ArtifactEvent = ApprovalCardArtifact | FileArtifact;

export type DraftListStatus =
  | 'PENDING_APPROVAL'
  | 'EXPIRED'
  | 'HISTORY'
  | 'APPROVED'
  | 'EXECUTED'
  | 'REJECTED';

export interface PendingDraft {
  name: string;
  type: string;
  branch: string | null;
  status: string;
  expires_at: string;
  creation: string;
  modified?: string;
  expired?: boolean;
  document_doctype?: string;
  document_name?: string;
}

/** Hasil `get_draft` — `payload` adalah string JSON yang di-parse UI. */
export interface DraftDetail {
  name: string;
  type: string;
  branch: string | null;
  status: string;
  payload: string;
  created_by_agent: string | null;
  rejection_reason: string | null;
  expires_at: string;
  server_summary?: Record<string, unknown>;
}

export interface DraftActionResult {
  status?: string;
  draft_status?: string;
  executed?: boolean;
  code?: string;
  message?: string;
  document?: string;
  doctype?: string;
  name?: string;
  payment_entry?: string;
  sales_order?: string;
  payment_confirmed?: boolean;
  already_paid?: boolean;
}

export interface AttachmentMeta {
  id: string;
  file_id?: string;
  file_name: string;
  file_url: string;
  file_size: number;
  format: string;
}

export type ModuleColumnFormat = 'text' | 'date' | 'currency' | 'number' | 'boolean' | 'percent';
export type ModuleCardFormat = 'number' | 'currency';
export type DomainCardFormat = 'number' | 'currency' | 'percent';
export type ModuleCardScope = 'company' | 'site';
export type ModuleFilterType = 'date' | 'date_range' | 'text' | 'select';
export type ModuleFilterKey =
  | 'date_from'
  | 'date_to'
  | 'date_range'
  | 'status'
  | 'party'
  | 'name'
  | 'q'
  | 'preset';

export interface ModuleFilterOption {
  value: string;
  label: string;
}

export interface ModuleColumn {
  key: string;
  label: string;
  field: string;
  format: ModuleColumnFormat;
}

export interface ModuleFilterDef {
  key: ModuleFilterKey;
  label: string;
  type: ModuleFilterType;
  options?: ModuleFilterOption[];
}

export interface ModuleCardMeta {
  key: string;
  label: string;
  format: ModuleCardFormat;
  scope: ModuleCardScope;
}

export interface QuotationConversionBreakdown {
  full_success: number;
  partial_success: number;
  no_conversion: number;
  pending_count: number;
  qty_conversion_percent: number | null;
  qty_source: 'sales_order_item' | 'status_fallback';
}

export interface DomainCardAction {
  module: string;
  preset?: string;
  filters?: ModuleFilters;
}

export interface DocumentActionContext {
  summary?: string;
  ruleLabel?: string;
  timing?: string;
}

export interface DomainCard {
  key: string;
  label: string;
  value: number | null;
  format: DomainCardFormat;
  currency?: string;
  delta_percent?: number | null;
  previous_value?: number;
  breakdown?: QuotationConversionBreakdown;
  action?: DomainCardAction;
}

export interface DomainModule {
  key: string;
  label: string;
  icon: string;
  row_count: number;
}

export interface DomainMeta {
  key: string;
  label: string;
  icon: string;
  color_token: string;
  module_count: number;
}

export interface DomainDetailData {
  domain: DomainMeta;
  company: {
    id: string;
    name: string;
    currency: string;
  };
  cards: DomainCard[];
  modules: DomainModule[];
}

export interface ModulePresetLabel {
  key: string;
  label: string;
}

export interface ModuleMeta {
  key: string;
  label: string;
  group: string;
  icon: string;
  doctype: string;
  columns: ModuleColumn[];
  filters: ModuleFilterDef[];
  cards: ModuleCardMeta[];
  preset_labels?: ModulePresetLabel[];
  has_detail?: boolean;
}

export interface ModuleCard extends ModuleCardMeta {
  value: number;
  currency?: string;
}

export type ModuleRowValue = string | number | boolean | null;
export type ModuleRow = Record<string, ModuleRowValue>;

export interface Pagination {
  page: number;
  page_size: number;
  total: number;
  total_pages: number;
}

export interface ModuleDoctypeMeta {
  doctype: string;
  label: string;
  columns: ModuleColumn[];
}

export interface ModuleFilters {
  date_from?: string;
  date_to?: string;
  date_range?: string;
  status?: string;
  party?: string;
  name?: string;
  q?: string;
  preset?: string;
}

export interface ModuleDetailData {
  module: ModuleMeta;
  cards: ModuleCard[];
  doctypes: ModuleDoctypeMeta[];
  rows: ModuleRow[];
  pagination: Pagination;
}

export interface ModuleListData {
  module: ModuleMeta;
  doctype: string;
  rows: ModuleRow[];
  pagination: Pagination;
  cards?: ModuleCard[];
}

export interface MonthlySalesPoint {
  month: string;
  label: string;
  total: number;
}

export interface CommandCenterDetectorCount {
  rule_key: string;
  label: string;
  count: number;
  total_value: number;
}

export interface CommandCenterBriefing {
  headline: string;
  highlights: string[];
  detector_counts: CommandCenterDetectorCount[];
  note: string;
}

export type CommandActionTarget =
  | {
      kind: 'document';
      module: string;
      name: string;
    }
  | {
      kind: 'module_filter';
      module: string;
      filters: ModuleFilters;
    };

export type CommandActionGroup = 'all' | 'daily' | 'analytic';

export interface CommandActionCounts {
  all: number;
  daily: number;
  analytic: number;
}

export interface SalesCommandCenterQuery {
  forceRefresh?: boolean;
  group?: CommandActionGroup;
  page?: number;
  pageSize?: number;
}

export interface CommandActionItem {
  id: string;
  rule_key: string;
  rule_label: string;
  priority_group: 'daily' | 'analytic';
  reference_doctype: string;
  reference_name: string;
  customer_name: string;
  amount: number;
  timing: string;
  summary: string;
  is_demo: boolean;
  target: CommandActionTarget;
}

export interface SalesCommandCenterData {
  company: {
    id: string;
    name: string;
    currency: string;
  };
  generated_at: string;
  cached: boolean;
  last_proactive_scan_at: string | null;
  monthly_sales: MonthlySalesPoint[];
  briefing: CommandCenterBriefing;
  actions: CommandActionItem[];
  actions_group: CommandActionGroup;
  actions_total: number;
  actions_page: number;
  actions_page_size: number;
  actions_total_pages: number;
  actions_counts: CommandActionCounts;
}

export interface DocumentDetailField {
  key: string;
  label: string;
  value: ModuleRowValue;
  format: ModuleColumnFormat;
}

export interface DocumentDetailData {
  module: ModuleMeta;
  doctype: string;
  name: string;
  company: {
    id: string;
    name: string;
    currency: string;
  };
  fields: DocumentDetailField[];
  items_columns: ModuleColumn[];
  items: ModuleRow[];
}

export type SearchResult =
  | {
      kind: 'module';
      module: ModuleMeta;
    }
  | {
      kind: 'document';
      module: ModuleMeta;
      doctype: string;
      name: string;
      row: ModuleRow;
    };

export interface BootstrapData {
  user: {
    id: string;
    name: string;
  };
  company: {
    id: string;
    name: string;
    currency: string;
  };
  agents: Branch[];
  domains: DomainMeta[];
  modules: ModuleMeta[];
  csrf_token: string;
}

export type SettingsResetSource = 'scheduled' | 'unknown';
export type SettingsTheme = 'Automatic' | 'Light' | 'Dark';
export type SettingsBrand = 'ekasa' | 'finto';

export interface BrandSettingsData {
  brand: {
    value: SettingsBrand;
    options: SettingsBrand[];
  };
}

export interface SettingsData {
  profile: {
    name: string;
    persona: string | null;
    status: string;
  };
  company: {
    id: string;
    name: string;
    currency: string;
  };
  quota: {
    limit: number;
    used: number;
    remaining: number | null;
    percent_used: number | null;
  };
  reset: {
    at: string | null;
    at_label: string | null;
    seconds_remaining: number | null;
    source: SettingsResetSource;
    scheduler_active: boolean;
  };
  theme: {
    value: SettingsTheme;
    options: SettingsTheme[];
  };
  company_context_persona: string;
  /** Bidang aktif yang punya proaktif; tab Insight Proaktif tampil bila tidak kosong (D11). */
  proactive_branches: ProactiveBranchGroup[];
}

export interface ProactiveBranchGroup {
  branch: string;
  label: string;
}

export interface ClientStaffUser {
  user: string;
  full_name: string;
  persona: string;
  status: string;
  enabled: boolean;
  is_channel_receiver: boolean;
  is_client_owner: boolean;
  has_logged_in: boolean;
}

export interface ClientStaffQuota {
  active_users: number;
  max_users: number;
  remaining_slots: number;
}

export interface ClientStaffAndRecipientsData {
  users: ClientStaffUser[];
  effective_recipients: string[];
  using_owner_fallback: boolean;
  quota: ClientStaffQuota;
}

export interface CreateClientStaffResponse {
  ok: boolean;
  user: string;
  full_name: string;
  persona: string;
  invitation_url: string;
  quota: ClientStaffQuota;
  users: ClientStaffUser[];
}

export interface RegenerateStaffInviteResponse {
  ok: boolean;
  user: string;
  invitation_url: string;
}

export interface DetectorSchedule {
  detector_key: string;
  label: string;
  enabled: number;
  frequency: 'daily' | 'weekly' | 'monthly';
  run_hour: number;
  day_of_week: string;
}

export interface DetectorSchedulesData {
  detectors: DetectorSchedule[];
  frequencies: string[];
  days: string[];
}

export interface ModulesApi {
  fetchBootstrap(): Promise<BootstrapData>;
  fetchDomain(key: string): Promise<DomainDetailData>;
  fetchSalesCommandCenter(params?: boolean | SalesCommandCenterQuery): Promise<SalesCommandCenterData>;
  fetchDocumentDetail(moduleKey: string, name: string): Promise<DocumentDetailData>;
  fetchModule(
    key: string,
    params?: { page?: number; pageSize?: number; filters?: ModuleFilters },
  ): Promise<ModuleDetailData>;
  fetchList(
    key: string,
    doctype: string,
    params?: { page?: number; pageSize?: number; filters?: ModuleFilters },
  ): Promise<ModuleListData>;
  search(q: string, limit?: number): Promise<SearchResult[]>;
  fetchSettings(): Promise<SettingsData>;
  fetchBrandSettings(): Promise<BrandSettingsData>;
  saveBrandSettings(brand: SettingsBrand, csrfToken: string): Promise<SettingsBrand>;
  fetchConversationSettings(): Promise<ConversationSettingsData>;
  saveConversationSettings(handoffMode: HandoffMode, csrfToken: string): Promise<HandoffMode>;
  fetchDetectorSchedules(): Promise<DetectorSchedulesData>;
  saveDetectorSchedules(detectors: DetectorSchedule[], csrfToken: string): Promise<void>;
  saveTheme(theme: SettingsTheme, csrfToken: string): Promise<void>;
  saveCompanyPersona(companyContextPersona: string, csrfToken: string): Promise<string>;
  fetchClientStaffAndRecipients(): Promise<ClientStaffAndRecipientsData>;
  setChannelReceiver(
    targetUser: string,
    enabled: boolean,
    csrfToken: string,
  ): Promise<ClientStaffAndRecipientsData>;
  createClientStaff(
    payload: { email: string; full_name: string; persona: string },
    csrfToken: string,
  ): Promise<CreateClientStaffResponse>;
  setClientStaffStatus(
    targetUser: string,
    status: 'Active' | 'Suspended',
    csrfToken: string,
  ): Promise<ClientStaffAndRecipientsData>;
  regenerateClientStaffInvite(
    targetUser: string,
    csrfToken: string,
  ): Promise<RegenerateStaffInviteResponse>;
}
