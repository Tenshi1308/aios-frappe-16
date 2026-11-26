<script setup lang="ts">
import { computed, onMounted, onUnmounted, reactive, ref, watch } from 'vue';
import { useModulesStore } from '../../stores/modules';
import type {
  ModuleCard,
  ModuleColumn,
  ModuleFilterDef,
  ModuleFilterKey,
  ModuleFilters,
  ModuleRow,
} from '../../types';
import { formatCurrency, formatNumber, formatShortDate } from '../../utils/format';
import { currentBrand } from '../../utils/theme';
import fintoAnalyzeDataImg from '../../assets/branding/finto-analyze-data-transparent.png';
import AppIcon from '../base/AppIcon.vue';
import ErrorState from '../base/ErrorState.vue';
import FintoDateRange from '../base/FintoDateRange.vue';
import FintoSelect from '../base/FintoSelect.vue';
import PaginationBar from '../base/PaginationBar.vue';

const isFintoBrand = computed(() => currentBrand.value === 'finto');

const props = defineProps<{ moduleKey: string }>();

const modules = useModulesStore();
const FILTER_DEBOUNCE_MS = 400;
let filterTimer: number | undefined;

const filterDraft = reactive<Record<string, string>>({
  date_from: '',
  date_to: '',
  date_range: '',
  status: '',
  party: '',
  name: '',
  q: '',
  preset: '',
});
const filterError = ref('');

const entry = computed(() => modules.dataFor(props.moduleKey));
const meta = computed(() => entry.value?.module ?? modules.byKey(props.moduleKey) ?? null);
const loading = computed(() => modules.isLoadingKey(props.moduleKey));
const error = computed(() => modules.errorFor(props.moduleKey));

const cards = computed<ModuleCard[]>(() => entry.value?.cards ?? []);
const columns = computed<ModuleColumn[]>(() => {
  const dtCols = entry.value?.doctypes[0]?.columns;
  if (dtCols && dtCols.length) return dtCols;
  return meta.value?.columns ?? [];
});
const rows = computed<ModuleRow[]>(() => entry.value?.rows ?? []);
const pagination = computed(
  () => entry.value?.pagination ?? { page: 1, page_size: 20, total: 0, total_pages: 0 },
);
const filterDefs = computed<ModuleFilterDef[]>(() => meta.value?.filters ?? []);

const cardCurrency = computed(() => {
  const c = cards.value.find((item) => item.currency)?.currency;
  return c ?? '';
});

function syncDraftFromStore() {
  filterError.value = '';
  const saved = (entry.value?.filters ?? {}) as Record<string, string | undefined>;
  filterDraft.date_from = saved.date_from ?? '';
  filterDraft.date_to = saved.date_to ?? '';
  filterDraft.status = saved.status ?? '';
  filterDraft.party = saved.party ?? '';
  filterDraft.name = saved.name ?? '';
  filterDraft.q = saved.q ?? '';
  filterDraft.preset = '';
  for (const def of filterDefs.value) {
    if (def.type !== 'date_range' && !(def.key in filterDraft)) {
      filterDraft[def.key] = saved[def.key] ?? '';
    } else if (def.type === 'text' && saved[def.key] !== undefined) {
      filterDraft[def.key] = saved[def.key] ?? '';
    }
  }
}

watch(
  () => props.moduleKey,
  (key) => {
    if (filterTimer) {
      window.clearTimeout(filterTimer);
      filterTimer = undefined;
    }
    syncDraftFromStore();
    if (!modules.dataFor(key) && !modules.isLoadingKey(key)) {
      void modules.refreshModule(key, { page: 1, filters: {} });
    }
  },
);

onUnmounted(() => {
  if (filterTimer) window.clearTimeout(filterTimer);
  modules.clearModule(props.moduleKey);
});

watch(
  () => entry.value?.filters,
  () => {
    syncDraftFromStore();
  },
);

onMounted(() => {
  syncDraftFromStore();
  if (!entry.value && !loading.value) {
    void modules.refreshModule(props.moduleKey, { page: 1, filters: {} });
  }
});

function formatCard(card: ModuleCard): string {
  if (card.format === 'currency') {
    return formatCurrency(card.value, card.currency || cardCurrency.value);
  }
  return formatNumber(card.value);
}

function scopeLabel(card: ModuleCard): string {
  if (card.scope === 'site') return 'Cakupan site';
  if (hasActiveFilter()) return 'Hasil filter';
  return 'Cakupan company';
}

function formatCell(row: ModuleRow, col: ModuleColumn): string {
  const raw = row[col.field];
  if (raw === null || raw === undefined || raw === '') return '—';
  if (col.format === 'currency') {
    return formatCurrency(
      typeof raw === 'number' || typeof raw === 'string' ? raw : String(raw),
      cardCurrency.value,
    );
  }
  if (col.format === 'number') {
    return formatNumber(typeof raw === 'number' || typeof raw === 'string' ? raw : String(raw));
  }
  if (col.format === 'percent') {
    return `${formatNumber(typeof raw === 'number' || typeof raw === 'string' ? raw : String(raw))}%`;
  }
  if (col.format === 'date') {
    return formatShortDate(raw);
  }
  if (col.format === 'boolean') {
    const truthy = raw === true || raw === 1 || raw === '1';
    return truthy ? 'Ya' : 'Tidak';
  }
  return String(raw);
}

function currentFiltersPayload(): ModuleFilters {
  const payload: ModuleFilters = {};
  for (const def of filterDefs.value) {
    if (def.type === 'date_range') {
      const from = filterDraft.date_from?.trim();
      const to = filterDraft.date_to?.trim();
      if (from) payload.date_from = from;
      if (to) payload.date_to = to;
      continue;
    }
    const val = filterDraft[def.key]?.trim();
    if (val) (payload as Record<string, string>)[def.key] = val;
  }
  return payload;
}

function hasActiveFilter(): boolean {
  return filterDefs.value.some((def) => {
    if (def.type === 'date_range') {
      return Boolean(filterDraft.date_from?.trim() || filterDraft.date_to?.trim());
    }
    return Boolean(filterDraft[def.key]?.trim());
  });
}

function statusOptionsFor(def: ModuleFilterDef) {
  if (def.key === 'status') return def.options ?? [];
  return [{ value: '', label: 'Semua' }, ...(def.options ?? [])];
}

function onDateRangeUpdate(range: { dateFrom: string; dateTo: string }) {
  filterDraft.date_from = range.dateFrom;
  filterDraft.date_to = range.dateTo;
  void onApplyFilter();
}

function onSelectFilterChange(key: ModuleFilterKey, val: string) {
  filterDraft[key] = val;
  void onApplyFilter();
}

function onTextFilterInput() {
  filterError.value = '';
  if (filterTimer) window.clearTimeout(filterTimer);
  filterTimer = window.setTimeout(() => {
    filterTimer = undefined;
    void onApplyFilter();
  }, FILTER_DEBOUNCE_MS);
}

async function onApplyFilter() {
  if (filterTimer) {
    window.clearTimeout(filterTimer);
    filterTimer = undefined;
  }
  const dFrom = filterDraft.date_from?.trim();
  const dTo = filterDraft.date_to?.trim();
  if (dFrom && dTo && dFrom > dTo) {
    filterError.value = 'Tanggal mulai tidak boleh melebihi tanggal akhir.';
    return;
  }
  filterError.value = '';
  await modules.applyFilter(props.moduleKey, currentFiltersPayload());
}

async function onResetFilter() {
  if (filterTimer) {
    window.clearTimeout(filterTimer);
    filterTimer = undefined;
  }
  filterError.value = '';
  filterDraft.preset = '';
  filterDraft.date_from = '';
  filterDraft.date_to = '';
  for (const def of filterDefs.value) {
    filterDraft[def.key] = '';
  }
  await modules.applyFilter(props.moduleKey, {});
}

function canOpenRow(row: ModuleRow): boolean {
  if (!meta.value?.has_detail) return false;
  const rawName = row.name;
  if (typeof rawName === 'string') return Boolean(rawName.trim());
  return typeof rawName === 'number' && Boolean(rawName);
}

function onOpenRow(row: ModuleRow) {
  if (!canOpenRow(row)) return;
  const docName = String(row.name).trim();
  void modules.openDocument(props.moduleKey, docName);
}

function onRowEnter(event: KeyboardEvent, row: ModuleRow) {
  if (!canOpenRow(row)) return;
  event.preventDefault();
  onOpenRow(row);
}

async function onRefresh() {
  await modules.refreshModule(props.moduleKey, {
    page: pagination.value.page,
    filters: currentFiltersPayload(),
  });
}

async function onChangePage(targetPage: number) {
  if (loading.value) return;
  await modules.loadPage(props.moduleKey, targetPage);
}
</script>

<template>
  <div class="mod-win">
    <header class="mod-head">
      <div class="mod-title">
        <span class="mod-icon">
          <AppIcon :name="meta?.icon || 'file'" :size="16" />
        </span>
        <div>
          <h4>{{ meta?.label || props.moduleKey }}</h4>
          <small v-if="meta?.group">{{ meta.group }} · Baca saja</small>
        </div>
      </div>
      <button
        class="desk-refresh"
        type="button"
        :disabled="loading"
        aria-label="Muat ulang modul"
        @click="onRefresh"
      >
        <AppIcon name="refresh" :size="14" :class="{ spin: loading }" />
        <span>{{ loading ? 'Memuat…' : 'Refresh' }}</span>
      </button>
    </header>

    <ErrorState
      v-if="error"
      :message="error"
      :loading="loading"
      container-class="desk-error"
      button-class="btn ghost"
      @retry="onRefresh"
    />

    <div v-if="loading && !entry" class="desk-state is-loading">Memuat data modul…</div>

    <template v-else-if="entry">
      <section v-if="cards.length" class="mod-cards" aria-label="Ringkasan modul">
        <article v-for="card in cards" :key="card.key" class="mod-card">
          <div class="mod-card-top">
            <span class="mod-card-label">{{ card.label }}</span>
            <span class="mod-card-scope">{{ scopeLabel(card) }}</span>
          </div>
          <div class="mod-card-val">
            <b>{{ formatCard(card) }}</b>
            <small v-if="card.currency">{{ card.currency }}</small>
          </div>
        </article>
      </section>

      <form
        v-if="filterDefs.length"
        class="mod-filters"
        aria-label="Filter dokumen"
        @submit.prevent="onApplyFilter"
      >
        <label
          v-for="f in filterDefs"
          :key="f.key"
          class="mod-filter-field"
          :class="{ 'is-date-range': f.type === 'date_range' }"
        >
          <span>{{ f.label }}</span>
          <FintoDateRange
            v-if="f.type === 'date_range'"
            :date-from="filterDraft.date_from"
            :date-to="filterDraft.date_to"
            :disabled="loading"
            :aria-label="f.label"
            @update:range="onDateRangeUpdate"
            @error="filterError = $event"
          />
          <FintoSelect
            v-else-if="f.type === 'select'"
            :model-value="filterDraft[f.key]"
            :options="statusOptionsFor(f)"
            :ariaLabel="f.label"
            :multi="f.key === 'status'"
            empty-label="Semua status"
            :disabled="loading"
            @update:model-value="onSelectFilterChange(f.key, String($event))"
          />
          <input
            v-else
            v-model="filterDraft[f.key]"
            type="text"
            :placeholder="f.label"
            :aria-label="f.label"
            @input="onTextFilterInput"
            @keydown.enter.prevent="onApplyFilter"
          />
        </label>
        <button
          v-if="hasActiveFilter()"
          class="btn ghost mod-filter-reset"
          type="button"
          :disabled="loading"
          title="Reset filter"
          aria-label="Reset filter"
          @click="onResetFilter"
        >
          <AppIcon name="x" :size="14" />
        </button>
        <div v-if="filterError" class="mod-filter-error" role="alert">
          {{ filterError }}
        </div>
      </form>

      <div v-if="!rows.length" class="desk-state">
        <img v-if="isFintoBrand" class="empty-mascot" :src="fintoAnalyzeDataImg" alt="Fino" />
        <span>Belum ada dokumen yang sesuai pada modul ini.</span>
      </div>

      <div v-else class="doc-table-wrap">
        <table class="doc-table">
          <thead>
            <tr>
              <th
                v-for="col in columns"
                :key="col.key"
                :class="{ num: col.format === 'currency' || col.format === 'number' || col.format === 'percent' }"
              >
                {{ col.label }}
              </th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="(row, ri) in rows"
              :key="String(row.name ?? ri)"
              :class="{ 'mod-row-clickable': canOpenRow(row) }"
              :tabindex="canOpenRow(row) ? 0 : undefined"
              @click="canOpenRow(row) && onOpenRow(row)"
              @keydown.enter="canOpenRow(row) && onRowEnter($event, row)"
            >
              <td
                v-for="col in columns"
                :key="col.key"
                :class="{ num: col.format === 'currency' || col.format === 'number' || col.format === 'percent' }"
              >
                {{ formatCell(row, col) }}
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <PaginationBar
        v-if="pagination.total > 0"
        :page="pagination.page"
        :total-pages="pagination.total_pages"
        :loading="loading"
        aria-label="Navigasi halaman modul"
        @change="onChangePage"
      />
    </template>
  </div>
</template>

<style scoped>
.mod-win {
  display: flex;
  flex-direction: column;
  gap: var(--space-12);
  height: 100%;
  min-height: 280px;
  color: var(--fg);
}
.mod-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-10);
}
.mod-title {
  display: flex;
  align-items: center;
  gap: var(--space-10);
  min-width: 0;
}
.mod-icon {
  width: 32px;
  height: 32px;
  border-radius: var(--radius-8);
  display: grid;
  place-items: center;
  background: var(--accent-soft);
  color: var(--accent-strong);
  flex: none;
}
.mod-title h4 {
  margin: 0;
  font-size: var(--fs-14);
  font-weight: var(--fw-700);
}
.mod-title small {
  display: block;
  color: var(--muted);
  font-size: var(--fs-11-5);
}
.mod-cards {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
  gap: var(--space-10);
}
.mod-card {
  display: flex;
  flex-direction: column;
  gap: var(--space-6);
  padding: var(--space-10) var(--space-12);
  border: 1px solid var(--line);
  border-radius: var(--radius-10);
  background: var(--surface-2);
  animation: rise2 var(--dur-20) ease-out;
}
.mod-card-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-6);
}
.mod-card-label {
  color: var(--muted);
  font-size: var(--fs-11-5);
  font-weight: var(--fw-600);
}
.mod-card-scope {
  padding: var(--space-1) var(--space-6);
  border-radius: var(--radius-pill);
  border: 1px solid var(--line);
  background: var(--surface);
  color: var(--faint);
  font-size: var(--fs-10);
}
.mod-card-val {
  display: flex;
  align-items: baseline;
  gap: var(--space-6);
}
.mod-card-val b {
  font-size: var(--fs-17);
  font-weight: var(--fw-700);
  font-variant-numeric: tabular-nums;
}
.mod-card-val small {
  color: var(--muted);
  font-size: var(--fs-11);
}
.mod-filters {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: var(--space-8);
  padding: var(--space-10);
  border: 1px solid var(--line);
  border-radius: var(--radius-10);
  background: var(--surface-2);
}
.mod-filter-field {
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
  flex: 1 1 130px;
  min-width: 120px;
}
.mod-filter-field.is-date-range {
  flex: 1.6 1 235px;
  min-width: 225px;
}
.mod-filter-field span {
  color: var(--muted);
  font-size: var(--fs-11);
  font-weight: var(--fw-600);
}
.mod-filter-field input {
  height: 32px;
  padding: var(--space-5) var(--space-8);
  border: 1px solid var(--line);
  border-radius: var(--radius-6);
  background: var(--surface);
  color: var(--fg);
  font-size: var(--fs-12);
  transition: border-color var(--dur-15) ease;
}
.mod-filter-reset {
  flex: none;
  width: 32px;
  height: 32px;
  padding: 0;
  display: inline-grid;
  place-items: center;
}
.mod-filter-error {
  width: 100%;
  color: var(--bad);
  font-size: var(--fs-11);
  font-weight: var(--fw-600);
  margin-top: var(--space-4);
  animation: errorShake var(--dur-30) ease-in-out;
}
@media (prefers-reduced-motion: reduce) {
  .mod-filter-error {
    animation: none;
  }
}
</style>
