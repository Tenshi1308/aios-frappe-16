import { ApiError, apiFetch, unwrapMessage } from './client';
import type {
  BootstrapData,
  BrandSettingsData,
  Branch,
  BranchWorker,
  ClientStaffAndRecipientsData,
  ClientStaffQuota,
  ClientStaffUser,
  CommandActionCounts,
  CommandActionGroup,
  CommandActionItem,
  CommandActionTarget,
  CommandCenterDetectorCount,
  ConversationSettingsData,
  DetectorSchedule,
  DetectorSchedulesData,
  CreateClientStaffResponse,
  DocumentDetailData,
  DocumentDetailField,
  DomainCard,
  DomainCardAction,
  DomainCardFormat,
  DomainDetailData,
  DomainMeta,
  DomainModule,
  HandoffMode,
  ModuleCard,
  ModuleCardFormat,
  ModuleCardMeta,
  ModuleCardScope,
  ModuleColumn,
  ModuleColumnFormat,
  ModuleDetailData,
  ModuleDoctypeMeta,
  ModuleFilterDef,
  ModuleFilterKey,
  ModuleFilters,
  ModuleFilterType,
  ModuleListData,
  ModuleMeta,
  ModulePresetLabel,
  ModuleRow,
  ModuleRowValue,
  ModulesApi,
  MonthlySalesPoint,
  Pagination,
  ProactiveBranchGroup,
  QuotationConversionBreakdown,
  RegenerateStaffInviteResponse,
  SalesCommandCenterData,
  SalesCommandCenterQuery,
  SearchResult,
  SettingsBrand,
  SettingsData,
  SettingsResetSource,
  SettingsTheme,
} from '../types';
import {
  ALLOWED_BRANDS,
  ALLOWED_THEMES,
  isSettingsBrand,
  isSettingsTheme,
  normalizeBrand,
  normalizeTheme,
} from '../utils/theme';

const DESKTOP_API = '/api/method/aios_v1.api.desktop';
const SWITCH_THEME_API = '/api/method/frappe.core.doctype.user.user.switch_theme';
const SAVE_COMPANY_PERSONA_API = '/api/method/aios_v1.api.desktop.save_company_persona';

const ALLOWED_FILTER_KEYS: ReadonlySet<ModuleFilterKey> = new Set([
  'date_from',
  'date_to',
  'date_range',
  'status',
  'party',
  'name',
  'q',
  'preset',
]);

function isRecord(value: unknown): value is Record<string, unknown> {
  return !!value && typeof value === 'object' && !Array.isArray(value);
}

function asString(value: unknown, fallback = ''): string {
  return typeof value === 'string' && value.trim() ? value : fallback;
}

function asNumber(value: unknown, fallback = 0): number {
  if (typeof value === 'number' && Number.isFinite(value)) return value;
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : fallback;
}

function asColumnFormat(value: unknown): ModuleColumnFormat {
  if (
    value === 'text' ||
    value === 'date' ||
    value === 'currency' ||
    value === 'number' ||
    value === 'boolean' ||
    value === 'percent'
  ) {
    return value;
  }
  return 'text';
}

function asCardFormat(value: unknown): ModuleCardFormat {
  return value === 'currency' ? 'currency' : 'number';
}

function asCardScope(value: unknown): ModuleCardScope {
  return value === 'site' ? 'site' : 'company';
}

function asFilterType(value: unknown): ModuleFilterType {
  if (value === 'date' || value === 'date_range' || value === 'select') return value;
  return 'text';
}

function mapColumns(raw: unknown): ModuleColumn[] {
  if (!Array.isArray(raw)) return [];
  return raw
    .filter(isRecord)
    .filter((c) => typeof c.key === 'string' && !!c.key && typeof c.field === 'string' && !!c.field)
    .map((c) => ({
      key: c.key as string,
      label: asString(c.label, c.key as string),
      field: c.field as string,
      format: asColumnFormat(c.format),
    }));
}

function mapFilters(raw: unknown): ModuleFilterDef[] {
  if (!Array.isArray(raw)) return [];
  return raw
    .filter(isRecord)
    .filter(
      (f): f is Record<string, unknown> & { key: ModuleFilterKey } =>
        typeof f.key === 'string' &&
        f.key !== 'preset' &&
        ALLOWED_FILTER_KEYS.has(f.key as ModuleFilterKey),
    )
    .map((f) => {
      const options = Array.isArray(f.options)
        ? f.options
            .filter(isRecord)
            .filter((o) => typeof o.value === 'string')
            .map((o) => ({
              value: o.value as string,
              label: asString(o.label, o.value as string),
            }))
        : undefined;
      return {
        key: f.key,
        label: asString(f.label, f.key),
        type: asFilterType(f.type),
        ...(options?.length ? { options } : {}),
      };
    });
}

function mapPresetLabels(raw: unknown): ModulePresetLabel[] {
  if (!Array.isArray(raw)) return [];
  return raw
    .filter(isRecord)
    .filter((p) => typeof p.key === 'string' && !!p.key.trim())
    .map((p) => ({
      key: (p.key as string).trim(),
      label: asString(p.label, (p.key as string).trim()),
    }));
}

function mapCardMetas(raw: unknown): ModuleCardMeta[] {
  if (!Array.isArray(raw)) return [];
  return raw
    .filter(isRecord)
    .filter((c) => typeof c.key === 'string' && !!c.key)
    .map((c) => ({
      key: c.key as string,
      label: asString(c.label, c.key as string),
      format: asCardFormat(c.format),
      scope: asCardScope(c.scope),
    }));
}

function mapDomainMeta(raw: unknown): DomainMeta | null {
  if (!isRecord(raw)) return null;
  if (typeof raw.key !== 'string' || !raw.key) return null;
  return {
    key: raw.key,
    label: asString(raw.label, raw.key),
    icon: asString(raw.icon, 'tag'),
    color_token: asString(raw.color_token, `domain-${raw.key}`),
    module_count: Math.max(0, Math.trunc(asNumber(raw.module_count, 0))),
  };
}

function parseOptionalFiniteNumber(value: unknown): number | null {
  if (typeof value === 'number') {
    return Number.isFinite(value) ? value : null;
  }
  if (typeof value === 'string' && value.trim()) {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : null;
  }
  return null;
}

function mapDomainBreakdown(raw: unknown): QuotationConversionBreakdown | undefined {
  if (!isRecord(raw)) return undefined;
  return {
    full_success: Math.max(0, Math.trunc(asNumber(raw.full_success, 0))),
    partial_success: Math.max(0, Math.trunc(asNumber(raw.partial_success, 0))),
    no_conversion: Math.max(0, Math.trunc(asNumber(raw.no_conversion, 0))),
    pending_count: Math.max(0, Math.trunc(asNumber(raw.pending_count, 0))),
    qty_conversion_percent: parseOptionalFiniteNumber(raw.qty_conversion_percent),
    qty_source: raw.qty_source === 'sales_order_item' ? 'sales_order_item' : 'status_fallback',
  };
}

function mapDomainAction(raw: unknown): DomainCardAction | undefined {
  if (!isRecord(raw) || typeof raw.module !== 'string' || !raw.module.trim()) return undefined;
  const action: DomainCardAction = { module: raw.module.trim() };
  if (typeof raw.preset === 'string' && raw.preset.trim()) {
    action.preset = raw.preset.trim();
  }
  if (isRecord(raw.filters)) {
    const cleaned = cleanFilters(raw.filters as ModuleFilters);
    if (Object.keys(cleaned).length > 0) {
      action.filters = cleaned;
    }
  }
  return action;
}

function mapDomainCard(raw: unknown): DomainCard | null {
  if (!isRecord(raw)) return null;
  if (typeof raw.key !== 'string' || !raw.key) return null;
  const format: DomainCardFormat =
    raw.format === 'currency' ? 'currency' : raw.format === 'percent' ? 'percent' : 'number';
  const card: DomainCard = {
    key: raw.key,
    label: asString(raw.label, raw.key),
    value: parseOptionalFiniteNumber(raw.value),
    format,
  };
  if (typeof raw.currency === 'string' && raw.currency.trim()) {
    card.currency = raw.currency.trim();
  }
  if ('delta_percent' in raw) {
    if (raw.delta_percent === null) {
      card.delta_percent = null;
    } else {
      const delta = parseOptionalFiniteNumber(raw.delta_percent);
      if (delta !== null) {
        card.delta_percent = delta;
      }
    }
  }
  const prev = parseOptionalFiniteNumber(raw.previous_value);
  if (prev !== null) {
    card.previous_value = prev;
  }
  const breakdown = mapDomainBreakdown(raw.breakdown);
  if (breakdown) {
    card.breakdown = breakdown;
  }
  const action = mapDomainAction(raw.action);
  if (action) {
    card.action = action;
  }
  return card;
}

function mapDomainModule(raw: unknown): DomainModule | null {
  if (!isRecord(raw)) return null;
  if (typeof raw.key !== 'string' || !raw.key) return null;
  return {
    key: raw.key,
    label: asString(raw.label, raw.key),
    icon: asString(raw.icon, 'file'),
    row_count: Math.max(0, Math.trunc(asNumber(raw.row_count, 0))),
  };
}

function mapModuleMeta(raw: unknown): ModuleMeta | null {
  if (!isRecord(raw)) return null;
  if (typeof raw.key !== 'string' || !raw.key || typeof raw.doctype !== 'string' || !raw.doctype) {
    return null;
  }
  const presetLabels = mapPresetLabels(raw.preset_labels);
  return {
    key: raw.key,
    label: asString(raw.label, raw.key),
    group: asString(raw.group),
    icon: asString(raw.icon, 'file'),
    doctype: raw.doctype,
    columns: mapColumns(raw.columns),
    filters: mapFilters(raw.filters),
    cards: mapCardMetas(raw.cards),
    ...(presetLabels.length > 0 ? { preset_labels: presetLabels } : {}),
    ...(typeof raw.has_detail === 'boolean' ? { has_detail: raw.has_detail } : {}),
  };
}

function mapCards(raw: unknown): ModuleCard[] {
  if (!Array.isArray(raw)) return [];
  return raw
    .filter(isRecord)
    .filter((c) => typeof c.key === 'string' && !!c.key)
    .map((c) => {
      const card: ModuleCard = {
        key: c.key as string,
        label: asString(c.label, c.key as string),
        value: asNumber(c.value, 0),
        format: asCardFormat(c.format),
        scope: asCardScope(c.scope),
      };
      if (typeof c.currency === 'string' && c.currency.trim()) {
        card.currency = c.currency;
      }
      return card;
    });
}

function mapRow(raw: unknown, allowedFields?: ReadonlySet<string>): ModuleRow | null {
  if (!isRecord(raw)) return null;
  const row: ModuleRow = {};
  for (const [k, v] of Object.entries(raw)) {
    if (allowedFields && allowedFields.size > 0 && !allowedFields.has(k)) continue;
    if (typeof v === 'string' || typeof v === 'number' || typeof v === 'boolean' || v === null) {
      row[k] = v as ModuleRowValue;
    } else if (typeof v === 'undefined') {
      row[k] = null;
    } else {
      row[k] = String(v);
    }
  }
  return row;
}

function mapRows(raw: unknown, columns: ModuleColumn[]): ModuleRow[] {
  if (!Array.isArray(raw)) return [];
  const allowed = new Set(columns.map((c) => c.field));
  allowed.add('name');
  return raw
    .map((item) => mapRow(item, allowed))
    .filter((item): item is ModuleRow => item !== null);
}

function mapPagination(raw: unknown): Pagination {
  if (!isRecord(raw)) {
    return { page: 1, page_size: 25, total: 0, total_pages: 0 };
  }
  return {
    page: Math.max(1, Math.trunc(asNumber(raw.page, 1))),
    page_size: Math.max(1, Math.trunc(asNumber(raw.page_size, 25))),
    total: Math.max(0, Math.trunc(asNumber(raw.total, 0))),
    total_pages: Math.max(0, Math.trunc(asNumber(raw.total_pages, 0))),
  };
}

function mapDoctypes(raw: unknown, fallback: ModuleMeta): ModuleDoctypeMeta[] {
  if (!Array.isArray(raw)) {
    return [{ doctype: fallback.doctype, label: fallback.label, columns: fallback.columns }];
  }
  const list = raw
    .filter(isRecord)
    .filter((d) => typeof d.doctype === 'string' && !!d.doctype)
    .map((d) => ({
      doctype: d.doctype as string,
      label: asString(d.label, d.doctype as string),
      columns: mapColumns(d.columns),
    }));
  return list.length
    ? list
    : [{ doctype: fallback.doctype, label: fallback.label, columns: fallback.columns }];
}

function mapWorkers(raw: unknown): BranchWorker[] {
  if (!Array.isArray(raw)) return [];
  return raw
    .filter(isRecord)
    .filter((w) => typeof w.key === 'string' && !!w.key)
    .map((w) => ({
      key: w.key as string,
      jobRole: asString(w.jobRole, w.key as string),
      exampleQuestions: Array.isArray(w.exampleQuestions)
        ? w.exampleQuestions.filter((q): q is string => typeof q === 'string' && !!q.trim())
        : [],
    }));
}

function mapBranches(raw: unknown): Branch[] {
  if (!Array.isArray(raw)) return [];
  return raw
    .filter(isRecord)
    .filter((b) => typeof b.key === 'string' && !!b.key)
    .map((b) => ({
      key: b.key as string,
      name: asString(b.name, b.key as string),
      description: asString(b.description),
      tagline: asString(b.tagline),
      workers: mapWorkers(b.workers),
      enabled: b.enabled !== false,
    }));
}

function cleanFilters(filters?: ModuleFilters): Record<string, string> {
  const out: Record<string, string> = {};
  if (!filters) return out;
  for (const key of ALLOWED_FILTER_KEYS) {
    const val = filters[key];
    if (typeof val === 'string' && val.trim()) {
      out[key] = val.trim();
    }
  }
  return out;
}

export async function fetchBootstrap(): Promise<BootstrapData> {
  const raw = unwrapMessage<unknown>(await apiFetch(`${DESKTOP_API}.bootstrap`));
  if (!isRecord(raw) || !isRecord(raw.user) || !isRecord(raw.company)) {
    throw new ApiError('Data bootstrap desktop tidak valid.');
  }
  const userId = asString(raw.user.id);
  const companyId = asString(raw.company.id);
  const currency = asString(raw.company.currency);
  const csrfToken = asString(raw.csrf_token);
  if (!userId || !companyId || !currency || !csrfToken) {
    throw new ApiError('Data bootstrap desktop tidak lengkap.');
  }
  const domains = Array.isArray(raw.domains)
    ? raw.domains.map(mapDomainMeta).filter((d): d is DomainMeta => d !== null)
    : [];
  const modules = Array.isArray(raw.modules)
    ? raw.modules.map(mapModuleMeta).filter((m): m is ModuleMeta => m !== null)
    : [];
  return {
    user: {
      id: userId,
      name: asString(raw.user.name, userId),
    },
    company: {
      id: companyId,
      name: asString(raw.company.name, companyId),
      currency,
    },
    agents: mapBranches(raw.agents),
    domains,
    modules,
    csrf_token: csrfToken,
  };
}

export async function fetchDomain(key: string): Promise<DomainDetailData> {
  const qs = new URLSearchParams({ domain: key });
  const raw = unwrapMessage<unknown>(await apiFetch(`${DESKTOP_API}.domain?${qs.toString()}`));
  if (!isRecord(raw) || !isRecord(raw.domain) || !isRecord(raw.company)) {
    throw new ApiError('Respons bidang tidak valid.');
  }
  const domKey = asString(raw.domain.key);
  if (!domKey) {
    throw new ApiError('Definisi bidang tidak valid.');
  }
  const modulesList = Array.isArray(raw.modules)
    ? raw.modules.map(mapDomainModule).filter((m): m is DomainModule => m !== null)
    : [];
  const cardsList = Array.isArray(raw.cards)
    ? raw.cards.map(mapDomainCard).filter((c): c is DomainCard => c !== null)
    : [];
  const domainMeta: DomainMeta = {
    key: domKey,
    label: asString(raw.domain.label, domKey),
    icon: asString(raw.domain.icon, 'tag'),
    color_token: asString(raw.domain.color_token, `domain-${domKey}`),
    module_count:
      typeof raw.domain.module_count === 'number'
        ? Math.max(0, Math.trunc(asNumber(raw.domain.module_count, 0)))
        : modulesList.length,
  };
  return {
    domain: domainMeta,
    company: {
      id: asString(raw.company.id),
      name: asString(raw.company.name, asString(raw.company.id)),
      currency: asString(raw.company.currency),
    },
    cards: cardsList,
    modules: modulesList,
  };
}

function mapMonthlySalesPoints(raw: unknown): MonthlySalesPoint[] {
  if (!Array.isArray(raw)) return [];
  return raw
    .filter(isRecord)
    .filter((p) => typeof p.month === 'string' && !!p.month.trim())
    .map((p) => ({
      month: (p.month as string).trim(),
      label: asString(p.label, (p.month as string).trim()),
      total: asNumber(p.total, 0),
    }));
}

function mapDetectorCounts(raw: unknown): CommandCenterDetectorCount[] {
  if (!Array.isArray(raw)) return [];
  return raw
    .filter(isRecord)
    .filter((d) => typeof d.rule_key === 'string' && !!d.rule_key.trim())
    .map((d) => ({
      rule_key: (d.rule_key as string).trim(),
      label: asString(d.label, (d.rule_key as string).trim()),
      count: Math.max(0, Math.trunc(asNumber(d.count, 0))),
      total_value: asNumber(d.total_value, 0),
    }));
}

function mapCommandActionTarget(raw: unknown): CommandActionTarget | null {
  if (!isRecord(raw) || typeof raw.module !== 'string' || !raw.module.trim()) return null;
  const mod = raw.module.trim();
  if (raw.kind === 'document') {
    if (typeof raw.name !== 'string' || !raw.name.trim()) return null;
    return {
      kind: 'document',
      module: mod,
      name: raw.name.trim(),
    };
  }
  if (raw.kind === 'module_filter') {
    return {
      kind: 'module_filter',
      module: mod,
      filters: cleanFilters(isRecord(raw.filters) ? (raw.filters as ModuleFilters) : undefined),
    };
  }
  return null;
}

function mapCommandActions(raw: unknown): CommandActionItem[] {
  if (!Array.isArray(raw)) return [];
  const out: CommandActionItem[] = [];
  for (const item of raw) {
    if (!isRecord(item) || typeof item.id !== 'string' || !item.id.trim()) continue;
    const target = mapCommandActionTarget(item.target);
    if (!target) continue;
    out.push({
      id: item.id.trim(),
      rule_key: asString(item.rule_key),
      rule_label: asString(item.rule_label, asString(item.rule_key)),
      priority_group: item.priority_group === 'daily' ? 'daily' : 'analytic',
      reference_doctype: asString(item.reference_doctype),
      reference_name: asString(item.reference_name),
      customer_name: asString(item.customer_name, '-'),
      amount: asNumber(item.amount, 0),
      timing: asString(item.timing, '-'),
      summary: asString(item.summary),
      is_demo: Boolean(item.is_demo),
      target,
    });
  }
  return out;
}

function asActionGroup(raw: unknown): CommandActionGroup {
  if (raw === 'daily' || raw === 'analytic' || raw === 'all') {
    return raw;
  }
  return 'all';
}

function mapActionCounts(raw: unknown, fallbackActions: CommandActionItem[]): CommandActionCounts {
  const dailyFallback = fallbackActions.filter((a) => a.priority_group === 'daily').length;
  const analyticFallback = fallbackActions.filter((a) => a.priority_group === 'analytic').length;
  if (!isRecord(raw)) {
    return {
      all: fallbackActions.length,
      daily: dailyFallback,
      analytic: analyticFallback,
    };
  }
  const daily = Math.max(0, Math.trunc(asNumber(raw.daily, dailyFallback)));
  const analytic = Math.max(0, Math.trunc(asNumber(raw.analytic, analyticFallback)));
  return {
    all: Math.max(0, Math.trunc(asNumber(raw.all, daily + analytic))),
    daily,
    analytic,
  };
}

export async function fetchSalesCommandCenter(
  params?: boolean | SalesCommandCenterQuery,
): Promise<SalesCommandCenterData> {
  const query: SalesCommandCenterQuery =
    typeof params === 'boolean' ? { forceRefresh: params } : (params ?? {});
  const qs = new URLSearchParams({
    force_refresh: query.forceRefresh ? '1' : '0',
    group: query.group ?? 'all',
    page: String(Math.max(1, Math.trunc(query.page ?? 1))),
    page_size: String(Math.min(100, Math.max(1, Math.trunc(query.pageSize ?? 20)))),
  });
  const raw = unwrapMessage<unknown>(
    await apiFetch(`${DESKTOP_API}.sales_command_center?${qs.toString()}`),
  );
  if (!isRecord(raw) || !isRecord(raw.company) || !isRecord(raw.briefing)) {
    throw new ApiError('Respons Sales Command Center tidak valid.');
  }
  const companyId = asString(raw.company.id);
  const currency = asString(raw.company.currency);
  if (!companyId || !currency) {
    throw new ApiError('Data company Sales Command Center tidak lengkap.');
  }
  const highlights = Array.isArray(raw.briefing.highlights)
    ? raw.briefing.highlights.filter((h): h is string => typeof h === 'string' && !!h.trim())
    : [];
  const lastScan =
    typeof raw.last_proactive_scan_at === 'string' && raw.last_proactive_scan_at.trim()
      ? raw.last_proactive_scan_at.trim()
      : null;
  const actions = mapCommandActions(raw.actions);
  const actionsPage = Math.max(1, Math.trunc(asNumber(raw.actions_page, query.page ?? 1)));
  const actionsPageSize = Math.min(
    100,
    Math.max(1, Math.trunc(asNumber(raw.actions_page_size, query.pageSize ?? 20))),
  );
  const actionsTotal = Math.max(0, Math.trunc(asNumber(raw.actions_total, actions.length)));
  const fallbackPages = actionsTotal > 0 ? Math.ceil(actionsTotal / actionsPageSize) : 0;
  const actionsTotalPages = Math.max(
    0,
    Math.trunc(asNumber(raw.actions_total_pages, fallbackPages)),
  );
  return {
    company: {
      id: companyId,
      name: asString(raw.company.name, companyId),
      currency,
    },
    generated_at: asString(raw.generated_at),
    cached: Boolean(raw.cached),
    last_proactive_scan_at: lastScan,
    monthly_sales: mapMonthlySalesPoints(raw.monthly_sales),
    briefing: {
      headline: asString(raw.briefing.headline),
      highlights,
      detector_counts: mapDetectorCounts(raw.briefing.detector_counts),
      note: asString(raw.briefing.note),
    },
    actions,
    actions_group: asActionGroup(raw.actions_group ?? query.group),
    actions_total: actionsTotal,
    actions_page: actionsPage,
    actions_page_size: actionsPageSize,
    actions_total_pages: actionsTotalPages,
    actions_counts: mapActionCounts(raw.actions_counts, actions),
  };
}

export async function fetchDocumentDetail(
  moduleKey: string,
  name: string,
): Promise<DocumentDetailData> {
  const qs = new URLSearchParams({ module: moduleKey, name });
  const raw = unwrapMessage<unknown>(await apiFetch(`${DESKTOP_API}.document?${qs.toString()}`));
  if (!isRecord(raw) || !isRecord(raw.company)) {
    throw new ApiError('Respons rincian dokumen tidak valid.');
  }
  const mod = mapModuleMeta(raw.module);
  const doctype = asString(raw.doctype);
  const docName = asString(raw.name);
  if (!mod || !doctype || !docName) {
    throw new ApiError('Data rincian dokumen tidak lengkap.');
  }
  const fields: DocumentDetailField[] = Array.isArray(raw.fields)
    ? raw.fields
        .filter(isRecord)
        .filter((f) => typeof f.key === 'string' && !!f.key)
        .map((f) => ({
          key: f.key as string,
          label: asString(f.label, f.key as string),
          value:
            typeof f.value === 'string' ||
            typeof f.value === 'number' ||
            typeof f.value === 'boolean' ||
            f.value === null
              ? (f.value as ModuleRowValue)
              : f.value === undefined
                ? null
                : String(f.value),
          format: asColumnFormat(f.format),
        }))
    : [];
  const itemsColumns = mapColumns(raw.items_columns);
  const items = itemsColumns.length > 0 ? mapRows(raw.items, itemsColumns) : [];
  return {
    module: mod,
    doctype,
    name: docName,
    company: {
      id: asString(raw.company.id),
      name: asString(raw.company.name, asString(raw.company.id)),
      currency: asString(raw.company.currency),
    },
    fields,
    items_columns: itemsColumns,
    items,
  };
}

export async function fetchModule(
  key: string,
  params: { page?: number; pageSize?: number; filters?: ModuleFilters } = {},
): Promise<ModuleDetailData> {
  const qs = new URLSearchParams();
  qs.set('module', key);
  if (params.page && params.page > 0) qs.set('page', String(params.page));
  if (params.pageSize && params.pageSize > 0) qs.set('page_size', String(params.pageSize));
  const cleaned = cleanFilters(params.filters);
  if (Object.keys(cleaned).length > 0) {
    qs.set('filters', JSON.stringify(cleaned));
  }
  const raw = unwrapMessage<unknown>(await apiFetch(`${DESKTOP_API}.module?${qs.toString()}`));
  if (!isRecord(raw)) {
    throw new ApiError('Respons modul tidak valid.');
  }
  const mod = mapModuleMeta(raw.module);
  if (!mod) {
    throw new ApiError('Definisi modul tidak valid.');
  }
  const doctypes = mapDoctypes(raw.doctypes, mod);
  const columns = doctypes[0]?.columns.length ? doctypes[0].columns : mod.columns;
  return {
    module: mod,
    cards: mapCards(raw.cards),
    doctypes,
    rows: mapRows(raw.rows, columns),
    pagination: mapPagination(raw.pagination),
  };
}

export async function fetchList(
  key: string,
  doctype: string,
  params: { page?: number; pageSize?: number; filters?: ModuleFilters } = {},
): Promise<ModuleListData> {
  const qs = new URLSearchParams();
  qs.set('module', key);
  qs.set('doctype', doctype);
  if (params.page && params.page > 0) qs.set('page', String(params.page));
  if (params.pageSize && params.pageSize > 0) qs.set('page_size', String(params.pageSize));
  const cleaned = cleanFilters(params.filters);
  if (Object.keys(cleaned).length > 0) {
    qs.set('filters', JSON.stringify(cleaned));
  }
  const raw = unwrapMessage<unknown>(await apiFetch(`${DESKTOP_API}.list?${qs.toString()}`));
  if (!isRecord(raw)) {
    throw new ApiError('Respons daftar dokumen tidak valid.');
  }
  const mod = mapModuleMeta(raw.module);
  if (!mod || typeof raw.doctype !== 'string' || !raw.doctype) {
    throw new ApiError('Data daftar dokumen tidak valid.');
  }
  return {
    module: mod,
    doctype: raw.doctype,
    rows: mapRows(raw.rows, mod.columns),
    pagination: mapPagination(raw.pagination),
    cards: Array.isArray(raw.cards) ? mapCards(raw.cards) : undefined,
  };
}

export async function search(q: string, limit?: number): Promise<SearchResult[]> {
  const trimmed = q.trim();
  if (!trimmed) return [];
  const qs = new URLSearchParams({ q: trimmed });
  if (limit && limit > 0) qs.set('limit', String(limit));
  const raw = unwrapMessage<unknown>(await apiFetch(`${DESKTOP_API}.search?${qs.toString()}`));
  if (!isRecord(raw) || !Array.isArray(raw.results)) return [];
  const out: SearchResult[] = [];
  for (const item of raw.results) {
    if (!isRecord(item)) continue;
    const kind = item.kind ?? item.type;
    const mod = mapModuleMeta(item.module);
    if (!mod) continue;
    if (kind === 'module') {
      out.push({ kind: 'module', module: mod });
    } else if (kind === 'document' && typeof item.doctype === 'string' && !!item.doctype) {
      const row = mapRow(item.row, new Set(mod.columns.map((c) => c.field))) ?? {};
      const name = asString(item.name, typeof row.name === 'string' ? row.name : '');
      if (!name) continue;
      out.push({
        kind: 'document',
        module: mod,
        doctype: item.doctype,
        name,
        row,
      });
    }
  }
  return out;
}

function asNullableNumber(value: unknown): number | null {
  if (value === null || typeof value === 'undefined') return null;
  if (typeof value === 'number' && Number.isFinite(value)) return value;
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : null;
}

function asResetSource(value: unknown): SettingsResetSource {
  return value === 'scheduled' ? 'scheduled' : 'unknown';
}

export async function fetchSettings(): Promise<SettingsData> {
  const raw = unwrapMessage<unknown>(await apiFetch(`${DESKTOP_API}.settings`));
  if (
    !isRecord(raw) ||
    !isRecord(raw.profile) ||
    !isRecord(raw.company) ||
    !isRecord(raw.quota) ||
    !isRecord(raw.reset)
  ) {
    throw new ApiError('Data pengaturan desktop tidak valid.');
  }

  const profileName = asString(raw.profile.name);
  const profileStatus = asString(raw.profile.status);
  const companyId = asString(raw.company.id);
  const companyCurrency = asString(raw.company.currency);
  if (!profileName || !companyId || !companyCurrency) {
    throw new ApiError('Data pengaturan desktop tidak lengkap.');
  }

  const personaRaw = asString(raw.profile.persona);
  const limit = Math.max(0, Math.trunc(asNumber(raw.quota.limit, 0)));
  const used = Math.max(0, Math.trunc(asNumber(raw.quota.used, 0)));
  const remainingRaw = asNullableNumber(raw.quota.remaining);
  const percentRaw = asNullableNumber(raw.quota.percent_used);

  const atRaw = asString(raw.reset.at);
  const atLabelRaw = asString(raw.reset.at_label);
  const secondsRaw = asNullableNumber(raw.reset.seconds_remaining);

  const themeRecord = isRecord(raw.theme) ? raw.theme : null;
  const themeValue = normalizeTheme(themeRecord?.value);
  const rawOptions = Array.isArray(themeRecord?.options)
    ? themeRecord.options.filter(isSettingsTheme)
    : [];
  const themeOptions: SettingsTheme[] = rawOptions.length > 0 ? rawOptions : [...ALLOWED_THEMES];
  const companyContextPersona = asString(raw.company_context_persona, '');
  const proactiveBranches: ProactiveBranchGroup[] = Array.isArray(raw.proactive_branches)
    ? raw.proactive_branches
        .filter(isRecord)
        .filter((g) => typeof g.branch === 'string' && !!g.branch)
        .map((g) => ({
          branch: g.branch as string,
          label: asString(g.label, g.branch as string),
        }))
    : [];

  return {
    profile: {
      name: profileName,
      persona: personaRaw || null,
      status: profileStatus,
    },
    company: {
      id: companyId,
      name: asString(raw.company.name, companyId),
      currency: companyCurrency,
    },
    quota: {
      limit,
      used,
      remaining: remainingRaw === null ? null : Math.max(0, Math.trunc(remainingRaw)),
      percent_used: percentRaw,
    },
    reset: {
      at: atRaw || null,
      at_label: atLabelRaw || null,
      seconds_remaining: secondsRaw === null ? null : Math.max(0, Math.trunc(secondsRaw)),
      source: asResetSource(raw.reset.source),
      scheduler_active: Boolean(raw.reset.scheduler_active),
    },
    theme: {
      value: themeValue,
      options: themeOptions,
    },
    company_context_persona: companyContextPersona,
    proactive_branches: proactiveBranches,
  };
}

export async function saveTheme(theme: SettingsTheme, csrfToken: string): Promise<void> {
  await apiFetch(SWITCH_THEME_API, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'X-Frappe-CSRF-Token': csrfToken,
    },
    body: JSON.stringify({ theme }),
  });
}

export async function fetchBrandSettings(): Promise<BrandSettingsData> {
  const raw = unwrapMessage<unknown>(await apiFetch(`${DESKTOP_API}.brand_settings`));
  if (!isRecord(raw) || !isRecord(raw.brand)) {
    throw new ApiError('Pengaturan desain tampilan tidak valid.');
  }
  const value = normalizeBrand(raw.brand.value);
  const options = Array.isArray(raw.brand.options)
    ? raw.brand.options.filter(isSettingsBrand)
    : [];
  return {
    brand: {
      value,
      options: options.length > 0 ? options : [...ALLOWED_BRANDS],
    },
  };
}

export async function saveBrandSettings(
  brand: SettingsBrand,
  csrfToken: string,
): Promise<SettingsBrand> {
  const raw = unwrapMessage<unknown>(
    await apiFetch(`${DESKTOP_API}.save_brand_settings`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-Frappe-CSRF-Token': csrfToken,
      },
      body: JSON.stringify({ brand }),
    }),
  );
  if (isRecord(raw) && isSettingsBrand(raw.brand)) {
    return raw.brand;
  }
  return normalizeBrand(brand);
}

function normalizeHandoffMode(value: unknown): HandoffMode {
  return value === 'auto' ? 'auto' : 'confirm';
}

export async function fetchConversationSettings(): Promise<ConversationSettingsData> {
  const raw = unwrapMessage<unknown>(await apiFetch(`${DESKTOP_API}.conversation_settings`));
  if (!isRecord(raw) || !isRecord(raw.handoff_mode)) {
    throw new ApiError('Pengaturan percakapan tidak valid.');
  }
  const value = normalizeHandoffMode(raw.handoff_mode.value);
  const options = Array.isArray(raw.handoff_mode.options)
    ? raw.handoff_mode.options.filter((v): v is HandoffMode => v === 'confirm' || v === 'auto')
    : [];
  return {
    handoff_mode: {
      value,
      options: options.length > 0 ? options : ['confirm', 'auto'],
    },
  };
}

export async function saveConversationSettings(
  handoffMode: HandoffMode,
  csrfToken: string,
): Promise<HandoffMode> {
  const raw = unwrapMessage<unknown>(
    await apiFetch(`${DESKTOP_API}.save_conversation_settings`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-Frappe-CSRF-Token': csrfToken,
      },
      body: JSON.stringify({ handoff_mode: handoffMode }),
    }),
  );
  if (isRecord(raw) && (raw.handoff_mode === 'confirm' || raw.handoff_mode === 'auto')) {
    return raw.handoff_mode;
  }
  return normalizeHandoffMode(handoffMode);
}

export async function saveCompanyPersona(
  companyContextPersona: string,
  csrfToken: string,
): Promise<string> {
  const raw = unwrapMessage<unknown>(
    await apiFetch(SAVE_COMPANY_PERSONA_API, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-Frappe-CSRF-Token': csrfToken,
      },
      body: JSON.stringify({ company_context_persona: companyContextPersona }),
    }),
  );
  if (isRecord(raw) && typeof raw.company_context_persona === 'string') {
    return raw.company_context_persona;
  }
  return companyContextPersona.trim();
}

function mapStaffUser(raw: unknown): ClientStaffUser | null {
  if (!isRecord(raw) || typeof raw.user !== 'string' || !raw.user.trim()) return null;
  const user = raw.user.trim();
  return {
    user,
    full_name: asString(raw.full_name, user),
    persona: asString(raw.persona, 'executive'),
    status: asString(raw.status, 'Active'),
    enabled: Boolean(raw.enabled),
    is_channel_receiver: Boolean(raw.is_channel_receiver),
    is_client_owner: Boolean(raw.is_client_owner),
    has_logged_in: Boolean(raw.has_logged_in),
  };
}

function mapStaffQuota(raw: unknown): ClientStaffQuota {
  if (!isRecord(raw)) {
    return { active_users: 0, max_users: 0, remaining_slots: 0 };
  }
  return {
    active_users: Math.max(0, Math.trunc(asNumber(raw.active_users, 0))),
    max_users: Math.max(0, Math.trunc(asNumber(raw.max_users, 0))),
    remaining_slots: Math.max(0, Math.trunc(asNumber(raw.remaining_slots, 0))),
  };
}

function mapStaffAndRecipients(raw: unknown): ClientStaffAndRecipientsData {
  if (!isRecord(raw)) {
    throw new ApiError('Respons daftar staf dan penerima tidak valid.');
  }
  const users = Array.isArray(raw.users)
    ? raw.users.map(mapStaffUser).filter((u): u is ClientStaffUser => u !== null)
    : [];
  const effectiveRecipients = Array.isArray(raw.effective_recipients)
    ? raw.effective_recipients.filter((r): r is string => typeof r === 'string' && !!r.trim())
    : [];
  return {
    users,
    effective_recipients: effectiveRecipients,
    using_owner_fallback: Boolean(raw.using_owner_fallback),
    quota: mapStaffQuota(raw.quota),
  };
}

export async function fetchClientStaffAndRecipients(): Promise<ClientStaffAndRecipientsData> {
  const raw = unwrapMessage<unknown>(
    await apiFetch(`${DESKTOP_API}.client_staff_and_recipients`),
  );
  return mapStaffAndRecipients(raw);
}

export async function setChannelReceiver(
  targetUser: string,
  enabled: boolean,
  csrfToken: string,
): Promise<ClientStaffAndRecipientsData> {
  const raw = unwrapMessage<unknown>(
    await apiFetch(`${DESKTOP_API}.set_channel_receiver`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-Frappe-CSRF-Token': csrfToken,
      },
      body: JSON.stringify({ target_user: targetUser, enabled }),
    }),
  );
  return mapStaffAndRecipients(raw);
}

export async function createClientStaff(
  payload: { email: string; full_name: string; persona: string },
  csrfToken: string,
): Promise<CreateClientStaffResponse> {
  const raw = unwrapMessage<unknown>(
    await apiFetch(`${DESKTOP_API}.create_client_staff`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-Frappe-CSRF-Token': csrfToken,
      },
      body: JSON.stringify(payload),
    }),
  );
  if (!isRecord(raw)) {
    throw new ApiError('Respons pembuatan staf tidak valid.');
  }
  const users = Array.isArray(raw.users)
    ? raw.users.map(mapStaffUser).filter((u): u is ClientStaffUser => u !== null)
    : [];
  return {
    ok: Boolean(raw.ok),
    user: asString(raw.user, payload.email),
    full_name: asString(raw.full_name, payload.full_name),
    persona: asString(raw.persona, payload.persona),
    invitation_url: asString(raw.invitation_url),
    quota: mapStaffQuota(raw.quota),
    users,
  };
}

export async function setClientStaffStatus(
  targetUser: string,
  status: 'Active' | 'Suspended',
  csrfToken: string,
): Promise<ClientStaffAndRecipientsData> {
  const raw = unwrapMessage<unknown>(
    await apiFetch(`${DESKTOP_API}.set_client_staff_status`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-Frappe-CSRF-Token': csrfToken,
      },
      body: JSON.stringify({ target_user: targetUser, status }),
    }),
  );
  return mapStaffAndRecipients(raw);
}

export async function regenerateClientStaffInvite(
  targetUser: string,
  csrfToken: string,
): Promise<RegenerateStaffInviteResponse> {
  const raw = unwrapMessage<unknown>(
    await apiFetch(`${DESKTOP_API}.regenerate_client_staff_invite`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-Frappe-CSRF-Token': csrfToken,
      },
      body: JSON.stringify({ target_user: targetUser }),
    }),
  );
  if (!isRecord(raw)) {
    throw new ApiError('Respons tautan undangan tidak valid.');
  }
  return {
    ok: Boolean(raw.ok),
    user: asString(raw.user, targetUser),
    invitation_url: asString(raw.invitation_url),
  };
}

export const modulesApi = {
  fetchBootstrap,
  fetchDomain,
  fetchSalesCommandCenter,
  fetchDocumentDetail,
  fetchModule,
  fetchList,
  search,
  fetchSettings,
  fetchBrandSettings,
  saveBrandSettings,
  fetchConversationSettings,
  saveConversationSettings,
  saveTheme,
  saveCompanyPersona,
  fetchClientStaffAndRecipients,
  setChannelReceiver,
  createClientStaff,
  setClientStaffStatus,
  regenerateClientStaffInvite,
  fetchDetectorSchedules,
  saveDetectorSchedules,
} satisfies ModulesApi;

export { reportClientError, type ClientErrorPayload } from './client';

const SALES_PROACTIVE_API = '/api/method/aios_v1.api.sales_proactive';

export async function fetchDetectorSchedules(): Promise<DetectorSchedulesData> {
  const raw = unwrapMessage<unknown>(await apiFetch(`${SALES_PROACTIVE_API}.get_detector_schedules`));
  if (!isRecord(raw) || !Array.isArray(raw.detectors)) {
    throw new ApiError('Jadwal detektor tidak valid.');
  }
  return {
    detectors: (raw.detectors as Record<string, unknown>[]).map((row) => ({
      detector_key: String(row.detector_key ?? ''),
      label: String(row.label ?? ''),
      enabled: Number(row.enabled ?? 0),
      frequency: (row.frequency === 'weekly' || row.frequency === 'monthly' ? row.frequency : 'daily') as DetectorSchedule['frequency'],
      run_hour: Number(row.run_hour ?? 0),
      day_of_week: String(row.day_of_week ?? ''),
    })),
    frequencies: Array.isArray(raw.frequencies) ? raw.frequencies.map(String) : ['daily', 'weekly', 'monthly'],
    days: Array.isArray(raw.days)
      ? raw.days.map(String)
      : ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'],
  };
}

export async function saveDetectorSchedules(
  detectors: DetectorSchedule[],
  csrfToken: string,
): Promise<void> {
  await apiFetch(`${SALES_PROACTIVE_API}.save_detector_schedules`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-Frappe-CSRF-Token': csrfToken },
    body: JSON.stringify({ detectors }),
  });
}
