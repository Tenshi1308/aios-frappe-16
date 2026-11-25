<script setup lang="ts">
import { computed, onMounted, watch } from 'vue';
import { useBranchesStore } from '../../stores/branches';
import { useChatStore } from '../../stores/chat';
import { useModulesStore } from '../../stores/modules';
import { useUiStore } from '../../stores/ui';
import type { ModuleColumnFormat, ModuleRowValue } from '../../types';
import { formatCurrency, formatNumber, formatShortDate } from '../../utils/format';
import AppIcon from '../base/AppIcon.vue';
import ErrorState from '../base/ErrorState.vue';

const props = defineProps<{ moduleKey: string; docName: string }>();

const modules = useModulesStore();
const branches = useBranchesStore();
const chat = useChatStore();
const ui = useUiStore();

const detail = computed(() => modules.documentFor(props.moduleKey, props.docName));
const actionContext = computed(() => modules.documentContextFor(props.moduleKey, props.docName));
const meta = computed(() => detail.value?.module ?? modules.byKey(props.moduleKey) ?? null);
const loading = computed(() => modules.isDocumentLoading(props.moduleKey, props.docName));
const error = computed(() => modules.documentErrorFor(props.moduleKey, props.docName));

const currency = computed(() => detail.value?.company.currency ?? '');
const fields = computed(() => detail.value?.fields ?? []);
const visibleFields = computed(() => {
  const all = fields.value;
  const cust = all.find((f) => f.key === 'customer');
  const custName = all.find((f) => f.key === 'customer_name');
  const custVal = cust?.value === null || cust?.value === undefined ? '' : String(cust.value).trim();
  const custNameVal =
    custName?.value === null || custName?.value === undefined ? '' : String(custName.value).trim();
  const hideDuplicateCustomerId = custVal !== '' && custVal === custNameVal;

  return all.filter((f) => {
    if (hideDuplicateCustomerId && f.key === 'customer') return false;
    if (f.value === null || f.value === undefined) return false;
    if (typeof f.value === 'string' && f.value.trim() === '') return false;
    return true;
  });
});
const itemsColumns = computed(() => detail.value?.items_columns ?? []);
const items = computed(() => detail.value?.items ?? []);

const resolvedBranchKey = computed(() => {
  const group = (detail.value?.module.group ?? meta.value?.group ?? '').trim().toLowerCase();
  const matched = group
    ? branches.branches.find(
        (b) => b.key.toLowerCase() === group || b.name.toLowerCase() === group,
      )
    : undefined;
  return matched?.key ?? branches.selectedKey ?? branches.branches[0]?.key ?? '';
});

function ensureLoaded() {
  if (!props.moduleKey || !props.docName) return;
  if (!detail.value && !loading.value) {
    void modules.refreshDocument(props.moduleKey, props.docName);
  }
}

watch(
  () => [props.moduleKey, props.docName] as const,
  () => {
    ensureLoaded();
  },
);

onMounted(() => {
  if (!branches.loaded && !branches.loading) {
    void branches.load();
  }
  ensureLoaded();
});

function formatValue(raw: ModuleRowValue, format: ModuleColumnFormat): string {
  if (raw === null || raw === undefined || raw === '') return '—';
  if (format === 'currency') {
    return formatCurrency(
      typeof raw === 'number' || typeof raw === 'string' ? raw : String(raw),
      currency.value,
    );
  }
  if (format === 'number') {
    return formatNumber(typeof raw === 'number' || typeof raw === 'string' ? raw : String(raw));
  }
  if (format === 'percent') {
    return `${formatNumber(typeof raw === 'number' || typeof raw === 'string' ? raw : String(raw))}%`;
  }
  if (format === 'date') {
    return formatShortDate(raw);
  }
  if (format === 'boolean') {
    const truthy = raw === true || raw === 1 || raw === '1';
    return truthy ? 'Ya' : 'Tidak';
  }
  return String(raw);
}

function isNumericFormat(format: ModuleColumnFormat): boolean {
  return format === 'currency' || format === 'number' || format === 'percent';
}

async function onRefresh() {
  await modules.refreshDocument(props.moduleKey, props.docName);
}

function onOpenInList() {
  void modules.openModule(props.moduleKey, { filters: { name: props.docName } });
}

function onAskAgent() {
  const branchKey = resolvedBranchKey.value;
  if (branchKey) {
    branches.selectBranch(branchKey);
  }
  ui.openAgent();
  if (branchKey) {
    const docLabel = detail.value?.name || props.docName;
    void chat.send(
      branchKey,
      `Tolong jelaskan status dan tindak lanjut untuk dokumen ${docLabel}.`,
    );
  }
}
</script>

<template>
  <div class="doc-win">
    <header class="doc-head">
      <div class="doc-title">
        <span class="doc-icon">
          <AppIcon :name="meta?.icon || 'file'" :size="16" />
        </span>
        <div>
          <h4>{{ detail?.name || props.docName }}</h4>
          <small>{{ detail?.doctype || meta?.label || props.moduleKey }} · Baca saja</small>
        </div>
      </div>
      <button
        class="desk-refresh"
        type="button"
        :disabled="loading"
        aria-label="Muat ulang dokumen"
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
      container-class="doc-banner doc-error"
      button-class="btn ghost"
      @retry="onRefresh"
    />

    <div v-else-if="loading && !detail" class="doc-state is-loading">Memuat rincian dokumen…</div>

    <template v-else-if="detail">
      <div class="doc-body">
        <section v-if="actionContext?.summary" class="doc-action-context" aria-label="Ringkasan temuan">
          <div v-if="actionContext.ruleLabel || actionContext.timing" class="doc-action-context-head">
            <strong v-if="actionContext.ruleLabel">{{ actionContext.ruleLabel }}</strong>
            <span v-if="actionContext.timing">{{ actionContext.timing }}</span>
          </div>
          <p class="doc-action-context-summary">{{ actionContext.summary }}</p>
        </section>

        <section v-if="visibleFields.length" class="doc-fields" aria-label="Ringkasan dokumen">
          <div v-for="field in visibleFields" :key="field.key" class="doc-field">
            <span class="doc-field-label">{{ field.label }}</span>
            <span class="doc-field-value" :class="{ num: isNumericFormat(field.format) }">
              {{ formatValue(field.value, field.format) }}
            </span>
          </div>
        </section>

        <section v-if="itemsColumns.length" class="doc-items" aria-label="Rincian item">
          <h3 class="sec">Item Dokumen</h3>
          <div v-if="!items.length" class="doc-empty">Tidak ada baris item pada dokumen ini.</div>
          <div v-else class="doc-table-wrap">
            <table class="doc-table">
              <thead>
                <tr>
                  <th
                    v-for="col in itemsColumns"
                    :key="col.key"
                    :class="{ num: isNumericFormat(col.format) }"
                  >
                    {{ col.label }}
                  </th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(item, idx) in items" :key="idx">
                  <td
                    v-for="col in itemsColumns"
                    :key="col.key"
                    :class="{ num: isNumericFormat(col.format) }"
                  >
                    {{ formatValue(item[col.field] ?? null, col.format) }}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>
      </div>

      <footer class="doc-foot">
        <button class="btn ghost" type="button" @click="onOpenInList">
          <AppIcon name="list" :size="14" />
          <span>Buka di daftar modul</span>
        </button>
        <button class="btn agent" type="button" @click="onAskAgent">
          <AppIcon name="sparkle" :size="14" />
          <span>Tanya agent</span>
        </button>
      </footer>
    </template>
  </div>
</template>
