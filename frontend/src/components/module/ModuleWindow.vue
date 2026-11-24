<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue';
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

const isFintoBrand = computed(() => currentBrand.value === 'finto');

const props = defineProps<{ moduleKey: string }>();

const modules = useModulesStore();

const filterDraft = reactive<Record<ModuleFilterKey, string>>({
  date_from: '',
  date_to: '',
  status: '',
  party: '',
  name: '',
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
  () => entry.value?.pagination ?? { page: 1, page_size: 25, total: 0, total_pages: 0 },
);
const filterDefs = computed<ModuleFilterDef[]>(() => meta.value?.filters ?? []);
const activePreset = computed(() => filterDraft.preset.trim());
const activePresetLabel = computed(() => {
  const key = activePreset.value;
  if (!key) return '';
  const found = meta.value?.preset_labels?.find((item) => item.key === key);
  return found?.label || key;
});

const cardCurrency = computed(() => {
  const c = cards.value.find((item) => item.currency)?.currency;
  return c ?? '';
});

function syncDraftFromStore() {
  filterError.value = '';
  const saved = entry.value?.filters ?? {};
  filterDraft.date_from = saved.date_from ?? '';
  filterDraft.date_to = saved.date_to ?? '';
  filterDraft.status = saved.status ?? '';
  filterDraft.party = saved.party ?? '';
  filterDraft.name = saved.name ?? '';
  filterDraft.preset = saved.preset ?? '';
}

watch(
  () => props.moduleKey,
  (key) => {
    syncDraftFromStore();
    if (!modules.dataFor(key) && !modules.isLoadingKey(key)) {
      void modules.refreshModule(key, { page: 1, filters: {} });
    }
  },
);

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
    const val = filterDraft[def.key]?.trim();
    if (val) payload[def.key] = val;
  }
  const hasConflictingManualFilter = Boolean(payload.date_from || payload.date_to || payload.status);
  const preset = filterDraft.preset.trim();
  if (preset && !hasConflictingManualFilter) {
    payload.preset = preset;
  }
  return payload;
}

function hasActiveFilter(): boolean {
  return Boolean(activePreset.value) || filterDefs.value.some((def) => !!filterDraft[def.key]?.trim());
}

async function onApplyFilter() {
  const dFrom = filterDraft.date_from?.trim();
  const dTo = filterDraft.date_to?.trim();
  if (dFrom && dTo && dFrom > dTo) {
    filterError.value = 'Tanggal mulai tidak boleh melebihi tanggal akhir.';
    return;
  }
  filterError.value = '';
  const payload = currentFiltersPayload();
  if (!payload.preset) {
    filterDraft.preset = '';
  }
  await modules.applyFilter(props.moduleKey, payload);
}

async function onClearPreset() {
  filterError.value = '';
  filterDraft.preset = '';
  await modules.applyFilter(props.moduleKey, currentFiltersPayload());
}

async function onResetFilter() {
  filterError.value = '';
  filterDraft.preset = '';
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

const canPrev = computed(() => !loading.value && pagination.value.page > 1);
const canNext = computed(
  () =>
    !loading.value &&
    pagination.value.total_pages > 0 &&
    pagination.value.page < pagination.value.total_pages,
);

async function onPrevPage() {
  if (!canPrev.value) return;
  await modules.loadPage(props.moduleKey, pagination.value.page - 1);
}

async function onNextPage() {
  if (!canNext.value) return;
  await modules.loadPage(props.moduleKey, pagination.value.page + 1);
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
        class="mod-refresh"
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
      container-class="mod-banner mod-error"
      button-class="btn ghost"
      @retry="onRefresh"
    />

    <div v-if="loading && !entry" class="mod-state is-loading">Memuat data modul…</div>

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

      <div v-if="activePreset" class="mod-preset-bar" role="status" aria-label="Preset filter aktif">
        <span class="mod-preset-chip">
          <span class="mod-preset-label">Preset aktif: {{ activePresetLabel }}</span>
          <button
            class="mod-preset-clear"
            type="button"
            :disabled="loading"
            aria-label="Hapus preset"
            @click="onClearPreset"
          >
            Hapus preset
          </button>
        </span>
      </div>

      <form
        v-if="filterDefs.length"
        class="mod-filters"
        aria-label="Filter dokumen"
        @submit.prevent="onApplyFilter"
      >
        <label v-for="f in filterDefs" :key="f.key" class="mod-filter-field">
          <span>{{ f.label }}</span>
          <input
            v-model="filterDraft[f.key]"
            :type="f.type === 'date' ? 'date' : 'text'"
            :placeholder="f.label"
            :aria-label="f.label"
            :max="f.key === 'date_from' && filterDraft.date_to ? filterDraft.date_to : undefined"
            :min="f.key === 'date_to' && filterDraft.date_from ? filterDraft.date_from : undefined"
            @input="filterError = ''"
          />
        </label>
        <div class="mod-filter-actions">
          <button class="btn agent" type="submit" :disabled="loading">Terapkan</button>
          <button
            v-if="hasActiveFilter()"
            class="btn ghost"
            type="button"
            :disabled="loading"
            @click="onResetFilter"
          >
            Reset
          </button>
        </div>
        <div v-if="filterError" class="mod-filter-error" role="alert">
          {{ filterError }}
        </div>
      </form>

      <div v-if="!rows.length" class="mod-state">
        <img v-if="isFintoBrand" class="empty-mascot" :src="fintoAnalyzeDataImg" alt="Fino" />
        <span>Belum ada dokumen yang sesuai pada modul ini.</span>
      </div>

      <div v-else class="mod-table-wrap">
        <table class="mod-table">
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

      <footer class="mod-foot">
        <span class="mod-page-info">
          Halaman {{ pagination.page }} dari {{ Math.max(1, pagination.total_pages) }} ·
          {{ formatNumber(pagination.total) }} baris
        </span>
        <div class="mod-page-btns">
          <button
            class="btn ghost"
            type="button"
            :disabled="!canPrev"
            aria-label="Halaman sebelumnya"
            @click="onPrevPage"
          >
            Sebelumnya
          </button>
          <button
            class="btn ghost"
            type="button"
            :disabled="!canNext"
            aria-label="Halaman berikutnya"
            @click="onNextPage"
          >
            Berikutnya
          </button>
        </div>
      </footer>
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
.mod-refresh {
  display: inline-flex;
  align-items: center;
  gap: var(--space-6);
  padding: var(--space-6) var(--space-10);
  border: 1px solid var(--line);
  border-radius: var(--radius-8);
  background: var(--surface-2);
  color: var(--fg);
  font-size: var(--fs-12);
  font-weight: var(--fw-600);
  transition: background var(--dur-15) ease, opacity var(--dur-15) ease, transform var(--dur-12) ease;
}
.mod-refresh:active:not(:disabled) {
  transform: scale(0.97);
}
.mod-refresh:hover:not(:disabled) {
  background: var(--hover);
}
.mod-refresh:disabled {
  opacity: 0.65;
  cursor: wait;
}
.mod-banner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-10);
  padding: var(--space-8) var(--space-12);
  border: 1px solid var(--line);
  border-radius: var(--radius-8);
  background: var(--surface-2);
  font-size: var(--fs-12);
}
.mod-error {
  border-color: var(--bad);
  background: var(--bad-soft);
  color: var(--bad);
  animation: errorShake var(--dur-30) ease-in-out;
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
.mod-filter-field span {
  color: var(--muted);
  font-size: var(--fs-11);
  font-weight: var(--fw-600);
}
.mod-filter-field input {
  padding: var(--space-6) var(--space-8);
  border: 1px solid var(--line);
  border-radius: var(--radius-6);
  background: var(--surface);
  color: var(--fg);
  font-size: var(--fs-12);
  transition: border-color var(--dur-15) ease;
}
.mod-filter-actions {
  display: flex;
  align-items: center;
  gap: var(--space-6);
}
.mod-filter-error {
  width: 100%;
  color: var(--bad);
  font-size: var(--fs-11);
  font-weight: var(--fw-600);
  margin-top: var(--space-4);
  animation: errorShake var(--dur-30) ease-in-out;
}
.mod-preset-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-8);
}
.mod-preset-chip {
  display: inline-flex;
  align-items: center;
  gap: var(--space-8);
  padding: var(--space-4) var(--space-10);
  border-radius: var(--radius-pill);
  border: 1px solid var(--accent);
  background: var(--accent-soft);
  color: var(--accent-strong);
  font-size: var(--fs-11-5);
  font-weight: var(--fw-600);
}
.mod-preset-clear {
  padding: var(--space-2) var(--space-8);
  border: 1px solid var(--line);
  border-radius: var(--radius-pill);
  background: var(--surface);
  color: var(--fg);
  font-size: var(--fs-11);
  font-weight: var(--fw-600);
  cursor: pointer;
  transition: background var(--dur-15) ease, border-color var(--dur-15) ease;
}
.mod-preset-clear:hover:not(:disabled) {
  background: var(--hover);
  border-color: var(--accent);
}
.mod-preset-clear:disabled {
  opacity: 0.6;
  cursor: wait;
}
.mod-row-clickable {
  cursor: pointer;
}
.mod-row-clickable:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: -2px;
}
.mod-state {
  flex: 1;
  display: grid;
  place-items: center;
  padding: var(--space-24) var(--space-12);
  border: 1px dashed var(--line);
  border-radius: var(--radius-10);
  background: var(--surface-2);
  color: var(--muted);
  font-size: var(--fs-12-5);
  text-align: center;
  animation: fade var(--dur-30) ease;
}
.mod-table-wrap {
  flex: 1;
  min-height: 0;
  overflow: auto;
  border: 1px solid var(--line);
  border-radius: var(--radius-10);
  background: var(--surface);
}
.mod-table {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--fs-12);
}
.mod-table th,
.mod-table td {
  padding: var(--space-8) var(--space-10);
  border-bottom: 1px solid var(--line);
  text-align: left;
  white-space: nowrap;
  transition: background var(--dur-15) ease;
}
.mod-table th {
  position: sticky;
  top: 0;
  background: var(--surface-2);
  color: var(--muted);
  font-size: var(--fs-11);
  font-weight: var(--fw-700);
}
.mod-table th.num,
.mod-table td.num {
  text-align: right;
  font-variant-numeric: tabular-nums;
}
.mod-table tbody tr:hover {
  background: var(--hover);
}
.mod-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-10);
  padding-top: var(--space-2);
}
.mod-page-info {
  color: var(--muted);
  font-size: var(--fs-12);
  font-variant-numeric: tabular-nums;
}
.mod-page-btns {
  display: flex;
  gap: var(--space-6);
}
.mod-page-btns button:disabled {
  opacity: 0.5;
  cursor: default;
}
@media (prefers-reduced-motion: reduce) {
  .mod-error,
  .mod-filter-error {
    animation: none;
  }
  .mod-refresh:active {
    transform: none;
  }
}
</style>
