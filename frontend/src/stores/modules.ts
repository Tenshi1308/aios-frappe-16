import { defineStore } from 'pinia';
import {
  fetchBootstrap,
  fetchBrandSettings,
  fetchConversationSettings,
  fetchDetectorSchedules,
  fetchDocumentDetail,
  fetchDomain,
  fetchList,
  fetchModule,
  fetchSalesCommandCenter,
  fetchSettings,
  saveBrandSettings,
  saveConversationSettings,
  saveDetectorSchedules,
  saveTheme,
  saveCompanyPersona,
  search as apiSearch,
  fetchClientStaffAndRecipients,
  setChannelReceiver as apiSetChannelReceiver,
  createClientStaff as apiCreateClientStaff,
  setClientStaffStatus as apiSetClientStaffStatus,
  regenerateClientStaffInvite as apiRegenerateClientStaffInvite,
} from '@modules-api';
import { useWindowManager } from '../composables/useWindowManager';
import { useSessionStore } from './session';
import { reportClientError } from '../api/client';
import {
  fetchTelegramStatus,
  createTelegramLinkToken,
  unlinkTelegramAccount,
  type TelegramLinkStatus,
} from '../api/connector';
import type {
  BrandSettingsData,
  ClientStaffAndRecipientsData,
  CommandActionGroup,
  ConversationSettingsData,
  DetectorSchedule,
  DetectorSchedulesData,
  CreateClientStaffResponse,
  DocumentActionContext,
  DocumentDetailData,
  DomainDetailData,
  DomainMeta,
  HandoffMode,
  ModuleDetailData,
  ModuleFilters,
  ModuleMeta,
  RegenerateStaffInviteResponse,
  SalesCommandCenterData,
  SearchResult,
  SettingsBrand,
  SettingsData,
  SettingsTabId,
  SettingsTheme,
} from '../types';
import { applyBrand, applyTheme } from '../utils/theme';

export interface ModuleEntryState extends ModuleDetailData {
  filters: ModuleFilters;
}

export const useModulesStore = defineStore('modules', {
  state: () => ({
    domains: [] as DomainMeta[],
    domainData: {} as Record<string, DomainDetailData>,
    domainLoadingByKey: {} as Record<string, boolean>,
    domainErrorByKey: {} as Record<string, string>,
    salesCommandCenter: null as SalesCommandCenterData | null,
    salesCommandCenterLoading: false,
    salesCommandCenterError: '',
    salesActionsOpen: false,
    salesActionsGroup: 'all' as CommandActionGroup,
    salesActionsPage: 1,
    salesActionsPageSize: 20,
    salesActionsData: null as SalesCommandCenterData | null,
    salesActionsLoading: false,
    salesActionsError: '',
    documentData: {} as Record<string, DocumentDetailData>,
    documentContextByKey: {} as Record<string, DocumentActionContext>,
    documentLoadingByKey: {} as Record<string, boolean>,
    documentErrorByKey: {} as Record<string, string>,
    modules: [] as ModuleMeta[],
    activeKey: null as string | null,
    moduleData: {} as Record<string, ModuleEntryState>,
    searchResults: [] as SearchResult[],
    loading: false,
    loadingByKey: {} as Record<string, boolean>,
    searchLoading: false,
    error: '',
    errorByKey: {} as Record<string, string>,
    searchError: '',
    settings: null as SettingsData | null,
    settingsLoading: false,
    settingsError: '',
    settingsTab: 'general' as SettingsTabId,
    brandSettings: null as BrandSettingsData | null,
    brandSettingsLoading: false,
    brandSettingsSaving: false,
    brandSettingsError: '',
    conversationSettings: null as ConversationSettingsData | null,
    conversationSettingsLoading: false,
    conversationSettingsSaving: false,
    conversationSettingsError: '',
    detectorSchedules: null as DetectorSchedulesData | null,
    detectorSchedulesLoading: false,
    detectorSchedulesSaving: false,
    detectorSchedulesError: '',
    themeSaving: false,
    telegramStatus: null as TelegramLinkStatus | null,
    telegramDeepLink: '' as string,
    telegramExpiresIn: null as number | null,
    telegramLoading: false,
    telegramError: '',
    staffData: null as ClientStaffAndRecipientsData | null,
    staffLoading: false,
    staffError: '',
    bootstrapped: false,
    bootstrapLoading: false,
    bootstrapError: '',
    _bootstrapPromise: null as Promise<void> | null,
    _bootstrapSeq: 0,
    _reqSeq: {} as Record<string, number>,
    _domainSeq: {} as Record<string, number>,
    _salesCmdSeq: 0,
    _salesActionsSeq: 0,
    _docSeq: {} as Record<string, number>,
    _searchSeq: 0,
    _settingsSeq: 0,
  }),
  getters: {
    domainByKey: (s) => (key: string) => s.domains.find((d) => d.key === key),
    domainDataFor: (s) => (key: string) => s.domainData[key] ?? null,
    isDomainLoadingKey: (s) => (key: string) => s.domainLoadingByKey[key] ?? false,
    domainErrorFor: (s) => (key: string) => s.domainErrorByKey[key] ?? '',
    documentFor: (s) => (moduleKey: string, docName: string) =>
      s.documentData[`${moduleKey}:${docName}`] ?? null,
    documentContextFor: (s) => (moduleKey: string, docName: string) =>
      s.documentContextByKey[`${moduleKey}:${docName}`] ?? null,
    isDocumentLoading: (s) => (moduleKey: string, docName: string) =>
      s.documentLoadingByKey[`${moduleKey}:${docName}`] ?? false,
    documentErrorFor: (s) => (moduleKey: string, docName: string) =>
      s.documentErrorByKey[`${moduleKey}:${docName}`] ?? '',
    byKey: (s) => (key: string) => s.modules.find((m) => m.key === key),
    grouped: (s) => {
      const map = new Map<string, ModuleMeta[]>();
      for (const m of s.modules) {
        const group = m.group || 'Lainnya';
        const list = map.get(group);
        if (list) list.push(m);
        else map.set(group, [m]);
      }
      return [...map.entries()].map(([group, items]) => ({ group, items }));
    },
    dataFor: (s) => (key: string) => s.moduleData[key] ?? null,
    isLoadingKey: (s) => (key: string) => s.loadingByKey[key] ?? false,
    errorFor: (s) => (key: string) => s.errorByKey[key] ?? '',
    bootstrapFailed: (s) => !s.bootstrapped && !!s.bootstrapError,
  },
  actions: {
    async loadBootstrap(force = false) {
      if (this.bootstrapped && !force) return;
      if (!force && this._bootstrapPromise) {
        return await this._bootstrapPromise;
      }
      const seq = ++this._bootstrapSeq;
      this.bootstrapLoading = true;
      this.loading = true;
      const promise = (async () => {
        try {
          const data = await fetchBootstrap();
          if (this._bootstrapSeq !== seq) return;
          this.domains = data.domains ?? [];
          this.modules = data.modules;
          this.bootstrapped = true;
          this.bootstrapError = '';
        } catch (err) {
          if (this._bootstrapSeq !== seq) return;
          // Bootstrap modul tidak boleh menjatuhkan shell (mis. Administrator ditolak _require_active_client).
          if (!this.bootstrapped) {
            this.domains = [];
            this.modules = [];
          }
          const message =
            err instanceof Error && err.message.trim()
              ? err.message
              : 'Katalog modul tidak dapat dimuat.';
          this.bootstrapError = message;
          const session = useSessionStore();
          void reportClientError(
            {
              message,
              context: 'loadBootstrap',
              stack: err instanceof Error ? (err.stack ?? '') : '',
            },
            session.csrfToken,
          );
        } finally {
          if (this._bootstrapSeq === seq) {
            this._bootstrapPromise = null;
            this.bootstrapLoading = false;
            this.loading = Object.values(this.loadingByKey).some(Boolean);
          }
        }
      })();
      this._bootstrapPromise = promise;
      return await promise;
    },

    async refreshModule(key: string, opts: { page?: number; filters?: ModuleFilters } = {}) {
      const seq = (this._reqSeq[key] ?? 0) + 1;
      this._reqSeq[key] = seq;
      this.loadingByKey[key] = true;
      this.loading = true;
      this.errorByKey[key] = '';
      this.error = '';

      const existing = this.moduleData[key];
      const filters: ModuleFilters = opts.filters ?? existing?.filters ?? {};
      const page = opts.page ?? existing?.pagination.page ?? 1;

      try {
        const detail = await fetchModule(key, { page, filters });
        if (this._reqSeq[key] !== seq) return;
        this.moduleData[key] = {
          ...detail,
          filters: { ...filters },
        };
        if (!this.modules.some((m) => m.key === detail.module.key)) {
          this.modules = [...this.modules, detail.module];
        }
      } catch (err) {
        if (this._reqSeq[key] !== seq) return;
        const msg = err instanceof Error && err.message.trim() ? err.message : 'Modul tidak dapat dimuat.';
        this.errorByKey[key] = msg;
        this.error = msg;
      } finally {
        if (this._reqSeq[key] === seq) {
          this.loadingByKey[key] = false;
          this.loading = this.bootstrapLoading || Object.values(this.loadingByKey).some(Boolean);
        }
      }
    },

    async refreshDomain(key: string) {
      if (!key || this.domainLoadingByKey[key]) return;
      const seq = (this._domainSeq[key] ?? 0) + 1;
      this._domainSeq[key] = seq;
      this.domainLoadingByKey[key] = true;
      this.domainErrorByKey[key] = '';

      try {
        const detail = await fetchDomain(key);
        if (this._domainSeq[key] !== seq) return;
        this.domainData[key] = detail;
        if (!this.domains.some((d) => d.key === detail.domain.key)) {
          this.domains = [...this.domains, detail.domain];
        }
      } catch (err) {
        if (this._domainSeq[key] !== seq) return;
        delete this.domainData[key];
        if (key === 'sales') {
          this.salesCommandCenter = null;
          this.salesCommandCenterError = '';
          this.salesActionsOpen = false;
          this.salesActionsData = null;
          this.salesActionsError = '';
        }
        const msg = err instanceof Error && err.message.trim() ? err.message : 'Bidang tidak dapat dimuat.';
        this.domainErrorByKey[key] = msg;
      } finally {
        if (this._domainSeq[key] === seq) {
          this.domainLoadingByKey[key] = false;
        }
      }
    },

    async refreshSalesCommandCenter(force = false) {
      if (this.salesCommandCenterLoading && !force) return;
      const seq = ++this._salesCmdSeq;
      this.salesCommandCenterLoading = true;
      this.salesCommandCenterError = '';
      try {
        const data = await fetchSalesCommandCenter({
          forceRefresh: force,
          group: 'daily',
          page: 1,
          pageSize: 5,
        });
        if (this._salesCmdSeq !== seq) return;
        this.salesCommandCenter = data;
        if (force && this.salesActionsOpen) {
          void this.loadSalesActionsPage({ forceRefresh: false, page: 1 });
        }
      } catch (err) {
        if (this._salesCmdSeq !== seq) return;
        this.salesCommandCenter = null;
        this.salesCommandCenterError =
          err instanceof Error && err.message.trim()
            ? err.message
            : 'Ringkasan Sales Command Center tidak dapat dimuat.';
        this.salesActionsData = null;
        this.salesActionsError = this.salesCommandCenterError;
      } finally {
        if (this._salesCmdSeq === seq) {
          this.salesCommandCenterLoading = false;
        }
      }
    },

    async openSalesActionsList(group: CommandActionGroup = 'all') {
      this.salesActionsOpen = true;
      await this.loadSalesActionsPage({ group, page: 1 });
    },

    closeSalesActionsList() {
      this.salesActionsOpen = false;
      this.salesActionsError = '';
    },

    async loadSalesActionsPage(
      opts: { group?: CommandActionGroup; page?: number; forceRefresh?: boolean } = {},
    ) {
      const seq = ++this._salesActionsSeq;
      const targetGroup = opts.group ?? this.salesActionsGroup;
      const targetPage = Math.max(1, Math.trunc(opts.page ?? this.salesActionsPage));
      this.salesActionsGroup = targetGroup;
      this.salesActionsPage = targetPage;
      this.salesActionsLoading = true;
      this.salesActionsError = '';
      try {
        const data = await fetchSalesCommandCenter({
          forceRefresh: Boolean(opts.forceRefresh),
          group: targetGroup,
          page: targetPage,
          pageSize: this.salesActionsPageSize,
        });
        if (this._salesActionsSeq !== seq) return;
        this.salesActionsData = data;
        this.salesActionsGroup = data.actions_group;
        this.salesActionsPage = data.actions_page;
      } catch (err) {
        if (this._salesActionsSeq !== seq) return;
        this.salesActionsData = null;
        this.salesActionsError =
          err instanceof Error && err.message.trim()
            ? err.message
            : 'Daftar tindakan lengkap tidak dapat dimuat.';
      } finally {
        if (this._salesActionsSeq === seq) {
          this.salesActionsLoading = false;
        }
      }
    },

    async openDomain(key: string) {
      if (!key) return;
      const meta = this.domainByKey(key) ?? this.domainDataFor(key)?.domain;
      const title = meta?.label ?? key;
      const sizeHint = key === 'sales' ? { w: 980, h: 640 } : undefined;
      const win = useWindowManager().open(`domain:${key}`, title, sizeHint);
      if (!this.domainDataFor(key)) {
        await this.refreshDomain(key);
        const loadedTitle = this.domainDataFor(key)?.domain.label;
        if (loadedTitle && win.title !== loadedTitle) {
          win.title = loadedTitle;
        }
      }
    },

    async openModule(key: string, opts?: { filters?: ModuleFilters }) {
      if (!key) return;
      this.activeKey = key;
      const meta = this.byKey(key) ?? this.dataFor(key)?.module;
      const title = meta?.label ?? key;
      const win = useWindowManager().open(`module:${key}`, title);
      if (opts?.filters) {
        await this.refreshModule(key, { page: 1, filters: opts.filters });
      } else if (!this.dataFor(key)) {
        await this.refreshModule(key, { page: 1, filters: {} });
      }
      const loadedTitle = this.dataFor(key)?.module.label;
      if (loadedTitle && win.title !== loadedTitle) {
        win.title = loadedTitle;
      }
    },

    clearModule(key: string) {
      if (!key) return;
      this._reqSeq[key] = (this._reqSeq[key] ?? 0) + 1;
      delete this.moduleData[key];
      delete this.loadingByKey[key];
      delete this.errorByKey[key];
      this.loading = this.bootstrapLoading || Object.values(this.loadingByKey).some(Boolean);
    },

    async refreshDocument(moduleKey: string, docName: string) {
      if (!moduleKey || !docName) return;
      const cacheKey = `${moduleKey}:${docName}`;
      const seq = (this._docSeq[cacheKey] ?? 0) + 1;
      this._docSeq[cacheKey] = seq;
      this.documentLoadingByKey[cacheKey] = true;
      this.documentErrorByKey[cacheKey] = '';

      try {
        const detail = await fetchDocumentDetail(moduleKey, docName);
        if (this._docSeq[cacheKey] !== seq) return;
        this.documentData[cacheKey] = detail;
      } catch (err) {
        if (this._docSeq[cacheKey] !== seq) return;
        delete this.documentData[cacheKey];
        const msg =
          err instanceof Error && err.message.trim()
            ? err.message
            : 'Rincian dokumen tidak dapat dimuat.';
        this.documentErrorByKey[cacheKey] = msg;
      } finally {
        if (this._docSeq[cacheKey] === seq) {
          this.documentLoadingByKey[cacheKey] = false;
        }
      }
    },

    async openDocument(moduleKey: string, docName: string, context?: DocumentActionContext) {
      if (!moduleKey || !docName) return;
      const cacheKey = `${moduleKey}:${docName}`;
      if (
        context &&
        (context.summary?.trim() || context.ruleLabel?.trim() || context.timing?.trim())
      ) {
        this.documentContextByKey[cacheKey] = {
          ...(context.ruleLabel ? { ruleLabel: context.ruleLabel } : {}),
          ...(context.timing ? { timing: context.timing } : {}),
          ...(context.summary ? { summary: context.summary } : {}),
        };
      } else {
        delete this.documentContextByKey[cacheKey];
      }
      const meta = this.byKey(moduleKey) ?? this.dataFor(moduleKey)?.module;
      const initialTitle = meta?.label ? `${meta.label}: ${docName}` : docName;
      const win = useWindowManager().open(`doc:${moduleKey}:${docName}`, initialTitle, {
        w: 760,
        h: 540,
      });
      if (!this.documentFor(moduleKey, docName)) {
        await this.refreshDocument(moduleKey, docName);
        const loaded = this.documentFor(moduleKey, docName);
        if (loaded) {
          win.title = `${loaded.module.label}: ${loaded.name}`;
        }
      }
    },

    async loadPage(key: string, page: number) {
      const targetPage = Math.max(1, Math.trunc(page));
      const existing = this.moduleData[key];
      if (!existing) {
        await this.refreshModule(key, { page: targetPage, filters: {} });
        return;
      }
      const seq = (this._reqSeq[key] ?? 0) + 1;
      this._reqSeq[key] = seq;
      this.loadingByKey[key] = true;
      this.loading = true;
      this.errorByKey[key] = '';
      this.error = '';

      const doctype = existing.doctypes[0]?.doctype ?? existing.module.doctype;
      try {
        const listed = await fetchList(key, doctype, {
          page: targetPage,
          pageSize: existing.pagination.page_size,
          filters: existing.filters,
        });
        if (this._reqSeq[key] !== seq) return;
        const current = this.moduleData[key];
        if (current) {
          this.moduleData[key] = {
            ...current,
            module: listed.module,
            rows: listed.rows,
            pagination: listed.pagination,
            cards: listed.cards ?? current.cards,
          };
        }
      } catch (err) {
        if (this._reqSeq[key] !== seq) return;
        const msg = err instanceof Error && err.message.trim() ? err.message : 'Halaman tidak dapat dimuat.';
        this.errorByKey[key] = msg;
        this.error = msg;
      } finally {
        if (this._reqSeq[key] === seq) {
          this.loadingByKey[key] = false;
          this.loading = this.bootstrapLoading || Object.values(this.loadingByKey).some(Boolean);
        }
      }
    },

    async applyFilter(key: string, filters: ModuleFilters) {
      const existing = this.moduleData[key];
      if (!existing) {
        await this.refreshModule(key, { page: 1, filters });
        return;
      }
      const seq = (this._reqSeq[key] ?? 0) + 1;
      this._reqSeq[key] = seq;
      this.loadingByKey[key] = true;
      this.loading = true;
      this.errorByKey[key] = '';
      this.error = '';

      const doctype = existing.doctypes[0]?.doctype ?? existing.module.doctype;
      try {
        const listed = await fetchList(key, doctype, {
          page: 1,
          pageSize: existing.pagination.page_size,
          filters,
        });
        if (this._reqSeq[key] !== seq) return;
        const current = this.moduleData[key];
        if (current) {
          this.moduleData[key] = {
            ...current,
            module: listed.module,
            rows: listed.rows,
            pagination: listed.pagination,
            filters: { ...filters },
            cards: listed.cards ?? current.cards,
          };
        }
      } catch (err) {
        if (this._reqSeq[key] !== seq) return;
        const msg = err instanceof Error && err.message.trim() ? err.message : 'Filter tidak dapat diterapkan.';
        this.errorByKey[key] = msg;
        this.error = msg;
      } finally {
        if (this._reqSeq[key] === seq) {
          this.loadingByKey[key] = false;
          this.loading = this.bootstrapLoading || Object.values(this.loadingByKey).some(Boolean);
        }
      }
    },

    async runSearch(q: string) {
      const trimmed = q.trim();
      const seq = ++this._searchSeq;
      if (!trimmed) {
        this.searchResults = [];
        this.searchLoading = false;
        this.searchError = '';
        return;
      }
      this.searchLoading = true;
      this.searchError = '';
      try {
        const results = await apiSearch(trimmed);
        if (this._searchSeq !== seq) return;
        this.searchResults = results;
      } catch (err) {
        if (this._searchSeq !== seq) return;
        this.searchResults = [];
        this.searchError = err instanceof Error && err.message.trim() ? err.message : 'Pencarian gagal.';
      } finally {
        if (this._searchSeq === seq) {
          this.searchLoading = false;
        }
      }
    },

    async loadSettings(force = false) {
      if (this.settingsLoading && !force) return;
      const seq = ++this._settingsSeq;
      this.settingsLoading = true;
      this.settingsError = '';
      try {
        const data = await fetchSettings();
        if (this._settingsSeq !== seq) return;
        this.settings = data;
      } catch (err) {
        if (this._settingsSeq !== seq) return;
        this.settingsError =
          err instanceof Error && err.message.trim()
            ? err.message
            : 'Data pengaturan tidak dapat dimuat.';
      } finally {
        if (this._settingsSeq === seq) {
          this.settingsLoading = false;
        }
      }
    },

    async openSettings(tab?: SettingsTabId) {
      if (tab) {
        this.settingsTab = tab;
      }
      useWindowManager().open('settings', 'Pengaturan');
      await Promise.all([
        this.loadSettings(true),
        this.loadBrandSettings(true),
        this.loadConversationSettings(true),
      ]);
    },

    async loadBrandSettings(force = false) {
      if (this.brandSettingsLoading || (this.brandSettings && !force)) return;
      this.brandSettingsLoading = true;
      this.brandSettingsError = '';
      try {
        const res = await fetchBrandSettings();
        this.brandSettings = res;
        applyBrand(res.brand.value);
      } catch (err) {
        this.brandSettingsError =
          err instanceof Error && err.message.trim()
            ? err.message
            : 'Pengaturan desain tampilan tidak dapat dimuat.';
      } finally {
        this.brandSettingsLoading = false;
      }
    },

    async setBrand(brand: SettingsBrand) {
      if (this.brandSettingsSaving) return;
      this.brandSettingsSaving = true;
      this.brandSettingsError = '';
      try {
        const session = useSessionStore();
        const saved = await saveBrandSettings(brand, session.csrfToken);
        applyBrand(saved);
        this.brandSettings = {
          brand: {
            value: saved,
            options: this.brandSettings?.brand.options ?? ['finto', 'ekasa'],
          },
        };
      } catch (err) {
        this.brandSettingsError =
          err instanceof Error && err.message.trim()
            ? err.message
            : 'Desain tampilan tidak dapat disimpan.';
      } finally {
        this.brandSettingsSaving = false;
      }
    },

    async loadConversationSettings(force = false) {
      if (this.conversationSettingsLoading || (this.conversationSettings && !force)) return;
      this.conversationSettingsLoading = true;
      this.conversationSettingsError = '';
      try {
        this.conversationSettings = await fetchConversationSettings();
      } catch (err) {
        this.conversationSettingsError =
          err instanceof Error && err.message.trim()
            ? err.message
            : 'Pengaturan percakapan tidak dapat dimuat.';
      } finally {
        this.conversationSettingsLoading = false;
      }
    },

    async loadDetectorSchedules(force = false) {
      if (this.detectorSchedulesLoading || (this.detectorSchedules && !force)) return;
      this.detectorSchedulesLoading = true;
      this.detectorSchedulesError = '';
      try {
        this.detectorSchedules = await fetchDetectorSchedules();
      } catch (err) {
        this.detectorSchedulesError =
          err instanceof Error && err.message.trim()
            ? err.message
            : 'Jadwal detektor tidak dapat dimuat.';
      } finally {
        this.detectorSchedulesLoading = false;
      }
    },

    async saveDetectorSchedule(detectors: DetectorSchedule[]) {
      if (this.detectorSchedulesSaving) return;
      this.detectorSchedulesSaving = true;
      this.detectorSchedulesError = '';
      try {
        const session = useSessionStore();
        await saveDetectorSchedules(detectors, session.csrfToken);
        this.detectorSchedules = {
          detectors,
          frequencies: this.detectorSchedules?.frequencies ?? ['daily', 'weekly', 'monthly'],
          days:
            this.detectorSchedules?.days ??
            ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'],
        };
      } catch (err) {
        this.detectorSchedulesError =
          err instanceof Error && err.message.trim()
            ? err.message
            : 'Jadwal detektor tidak dapat disimpan.';
      } finally {
        this.detectorSchedulesSaving = false;
      }
    },

    async setHandoffMode(mode: HandoffMode) {
      if (this.conversationSettingsSaving) return;
      this.conversationSettingsSaving = true;
      this.conversationSettingsError = '';
      try {
        const session = useSessionStore();
        const saved = await saveConversationSettings(mode, session.csrfToken);
        this.conversationSettings = {
          handoff_mode: {
            value: saved,
            options: this.conversationSettings?.handoff_mode.options ?? ['confirm', 'auto'],
          },
        };
      } catch (err) {
        this.conversationSettingsError =
          err instanceof Error && err.message.trim()
            ? err.message
            : 'Mode pindah cabang tidak dapat disimpan.';
      } finally {
        this.conversationSettingsSaving = false;
      }
    },

    async setTheme(value: SettingsTheme) {
      if (this.themeSaving) return;
      this.themeSaving = true;
      this.settingsError = '';
      try {
        const session = useSessionStore();
        await saveTheme(value, session.csrfToken);
        applyTheme(value);
        if (this.settings) {
          this.settings.theme.value = value;
        }
      } catch (err) {
        this.settingsError =
          err instanceof Error && err.message.trim()
            ? err.message
            : 'Tema tidak dapat disimpan.';
      } finally {
        this.themeSaving = false;
      }
    },
    async saveCompanyPersona(persona: string): Promise<string> {
      const session = useSessionStore();
      const cleaned = await saveCompanyPersona(persona, session.csrfToken);
      if (this.settings) {
        this.settings.company_context_persona = cleaned;
      }
      return cleaned;
    },
    async loadTelegramStatus() {
      try {
        this.telegramLoading = true;
        this.telegramError = '';
        this.telegramStatus = await fetchTelegramStatus();
      } catch (err: unknown) {
        this.telegramError = err instanceof Error ? err.message : 'Gagal memuat status Telegram.';
      } finally {
        this.telegramLoading = false;
      }
    },
    async generateTelegramLink() {
      const session = useSessionStore();
      try {
        this.telegramLoading = true;
        this.telegramError = '';
        const res = await createTelegramLinkToken(session.csrfToken);
        this.telegramDeepLink = res.deep_link;
        this.telegramExpiresIn = res.expires_in_seconds;
      } catch (err: unknown) {
        this.telegramError = err instanceof Error ? err.message : 'Gagal membuat tautan Telegram.';
      } finally {
        this.telegramLoading = false;
      }
    },
    async unlinkTelegram() {
      const session = useSessionStore();
      try {
        this.telegramLoading = true;
        this.telegramError = '';
        await unlinkTelegramAccount(session.csrfToken);
        this.telegramStatus = { linked: false };
        this.telegramDeepLink = '';
        this.telegramExpiresIn = null;
      } catch (err: unknown) {
        this.telegramError = err instanceof Error ? err.message : 'Gagal memutuskan tautan Telegram.';
      } finally {
        this.telegramLoading = false;
      }
    },
    async loadClientStaffAndRecipients() {
      const session = useSessionStore();
      if (!(session.context?.roles ?? []).includes('AIOS Client Owner')) return;
      try {
        this.staffLoading = true;
        this.staffError = '';
        this.staffData = await fetchClientStaffAndRecipients();
      } catch (err: unknown) {
        this.staffError =
          err instanceof Error ? err.message : 'Gagal memuat daftar staf dan penerima.';
      } finally {
        this.staffLoading = false;
      }
    },
    async toggleChannelReceiver(targetUser: string, enabled: boolean) {
      const session = useSessionStore();
      try {
        this.staffLoading = true;
        this.staffError = '';
        this.staffData = await apiSetChannelReceiver(targetUser, enabled, session.csrfToken);
      } catch (err: unknown) {
        this.staffError =
          err instanceof Error ? err.message : 'Gagal memperbarui penerima notifikasi.';
        throw err;
      } finally {
        this.staffLoading = false;
      }
    },
    async addClientStaff(payload: {
      email: string;
      full_name: string;
      persona: string;
    }): Promise<CreateClientStaffResponse> {
      const session = useSessionStore();
      this.staffLoading = true;
      this.staffError = '';
      try {
        const res = await apiCreateClientStaff(payload, session.csrfToken);
        await this.loadClientStaffAndRecipients();
        return res;
      } catch (err: unknown) {
        this.staffError = err instanceof Error ? err.message : 'Gagal menambahkan staf baru.';
        throw err;
      } finally {
        this.staffLoading = false;
      }
    },
    async changeClientStaffStatus(targetUser: string, status: 'Active' | 'Suspended') {
      const session = useSessionStore();
      try {
        this.staffLoading = true;
        this.staffError = '';
        this.staffData = await apiSetClientStaffStatus(targetUser, status, session.csrfToken);
      } catch (err: unknown) {
        this.staffError = err instanceof Error ? err.message : 'Gagal mengubah status staf.';
        throw err;
      } finally {
        this.staffLoading = false;
      }
    },
    async regenerateStaffInvite(targetUser: string): Promise<RegenerateStaffInviteResponse> {
      const session = useSessionStore();
      this.staffLoading = true;
      this.staffError = '';
      try {
        return await apiRegenerateClientStaffInvite(targetUser, session.csrfToken);
      } catch (err: unknown) {
        this.staffError =
          err instanceof Error ? err.message : 'Gagal membuat ulang tautan undangan.';
        throw err;
      } finally {
        this.staffLoading = false;
      }
    },
  },
});
