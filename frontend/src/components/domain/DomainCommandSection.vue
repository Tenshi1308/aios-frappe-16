<script setup lang="ts">
import { computed } from 'vue';
import { useModulesStore } from '../../stores/modules';
import type {
  CommandActionCounts,
  CommandActionGroup,
  CommandActionItem,
  CommandCenterDetectorCount,
  SalesCommandCenterData,
} from '../../types';
import { formatCurrency, formatDateTime, formatNumber } from '../../utils/format';
import AppIcon from '../base/AppIcon.vue';
import ErrorState from '../base/ErrorState.vue';
import SalesMonthlyChart from './SalesMonthlyChart.vue';

type PageSlot = { kind: 'page'; page: number } | { kind: 'ellipsis'; key: string };

const SUMMARY_DAILY_LIMIT = 5;

const props = defineProps<{
  data: SalesCommandCenterData | null;
  loading: boolean;
  error: string;
}>();

const emit = defineEmits<{
  retry: [];
}>();

const modules = useModulesStore();

const currency = computed(() => props.data?.company.currency ?? '');

const chartMeta = computed(() => {
  if (!props.data) return '';
  const curr = props.data.company.currency;
  const updated = formatDateTime(props.data.generated_at);
  return updated ? `${curr} · ${updated}` : curr;
});

const scanMeta = computed(() => {
  if (!props.data) return '';
  if (props.data.last_proactive_scan_at) {
    return `Scan proaktif: ${formatDateTime(props.data.last_proactive_scan_at)}`;
  }
  return 'Ringkasan langsung';
});

const activeCounts = computed<CommandActionCounts>(() => {
  const source = modules.salesActionsOpen ? (modules.salesActionsData ?? props.data) : props.data;
  if (!source) {
    return { all: 0, daily: 0, analytic: 0 };
  }
  return source.actions_counts;
});

const summaryActions = computed(() =>
  (props.data?.actions ?? [])
    .filter((item) => item.priority_group === 'daily')
    .slice(0, SUMMARY_DAILY_LIMIT),
);

const fullData = computed(() => modules.salesActionsData);
const isFullMode = computed(() => modules.salesActionsOpen);
const activeGroup = computed<CommandActionGroup>(() => modules.salesActionsGroup);

const visibleActions = computed(() =>
  isFullMode.value ? (fullData.value?.actions ?? []) : summaryActions.value,
);

const activeTotal = computed(() =>
  isFullMode.value ? (fullData.value?.actions_total ?? 0) : activeCounts.value.all,
);

const currentPage = computed(() =>
  fullData.value?.actions_page ?? modules.salesActionsPage,
);

const totalPages = computed(() => fullData.value?.actions_total_pages ?? 0);

const pageSlots = computed<PageSlot[]>(() => {
  const total = totalPages.value;
  const current = currentPage.value;
  if (total <= 1) return [];
  if (total <= 7) {
    return Array.from({ length: total }, (_, idx) => ({ kind: 'page', page: idx + 1 }));
  }
  const pages = new Set<number>([1, total, current - 1, current, current + 1]);
  const sorted = [...pages].filter((p) => p >= 1 && p <= total).sort((a, b) => a - b);
  const out: PageSlot[] = [];
  for (let i = 0; i < sorted.length; i += 1) {
    const pageNum = sorted[i];
    if (i > 0 && pageNum - sorted[i - 1] > 1) {
      out.push({ kind: 'ellipsis', key: `gap-${sorted[i - 1]}-${pageNum}` });
    }
    out.push({ kind: 'page', page: pageNum });
  }
  return out;
});

const filterOptions = computed(() => [
  { key: 'all' as const, label: 'Semua', count: activeCounts.value.all },
  { key: 'daily' as const, label: 'Harian', count: activeCounts.value.daily },
  { key: 'analytic' as const, label: 'Analitik', count: activeCounts.value.analytic },
]);

const actionsHeaderMeta = computed(() => {
  if (isFullMode.value) {
    return `${formatNumber(activeTotal.value)} item · Baca saja`;
  }
  if (activeCounts.value.all > 0) {
    return `Top ${formatNumber(summaryActions.value.length)} harian dari ${formatNumber(activeCounts.value.all)} · Baca saja`;
  }
  return '0 item · Baca saja';
});

const emptyActionsMessage = computed(() => {
  if (isFullMode.value) {
    return 'Belum ada tindakan pada grup ini.';
  }
  if (activeCounts.value.analytic > 0) {
    return `Belum ada tindakan harian mendesak; tersedia ${formatNumber(activeCounts.value.analytic)} sinyal analitik.`;
  }
  return 'Belum ada temuan atau tindakan yang perlu ditindaklanjuti saat ini.';
});

function formatDetectorChip(det: CommandCenterDetectorCount): string {
  const countText = formatNumber(det.count);
  if (det.total_value > 0) {
    return `${det.label}: ${countText} (${formatCurrency(det.total_value, currency.value)})`;
  }
  return `${det.label}: ${countText}`;
}

function formatActionAmount(amount: number): string {
  return amount !== 0 ? formatCurrency(amount, currency.value) : '—';
}

function onActionClick(item: CommandActionItem) {
  if (item.target.kind === 'document') {
    if (!item.target.name) return;
    void modules.openDocument(item.target.module, item.target.name);
    return;
  }
  if (item.target.kind === 'module_filter') {
    void modules.openModule(item.target.module, { filters: item.target.filters });
  }
}

function onOpenAllActions() {
  void modules.openSalesActionsList('all');
}

function onCloseAllActions() {
  modules.closeSalesActionsList();
}

function onSelectGroup(group: CommandActionGroup) {
  if (modules.salesActionsLoading) return;
  void modules.loadSalesActionsPage({ group, page: 1 });
}

function onGoToPage(page: number) {
  if (modules.salesActionsLoading || page < 1) return;
  if (totalPages.value > 0 && page > totalPages.value) return;
  if (page === currentPage.value && fullData.value) return;
  void modules.loadSalesActionsPage({ page });
}

function onRetryActionsList() {
  void modules.loadSalesActionsPage();
}
</script>

<template>
  <section class="domain-cmd" aria-label="Pusat komando bidang">
    <ErrorState
      v-if="props.error"
      :message="props.error"
      :loading="props.loading"
      container-class="domain-banner domain-error"
      button-class="btn ghost"
      @retry="emit('retry')"
    />

    <div v-else-if="props.loading && !props.data" class="domain-cmd-state is-loading">
      Memuat grafik, briefing, dan daftar tindakan…
    </div>

    <div v-else-if="props.data" class="domain-command-grid">
      <section class="domain-cmd-panel" aria-label="Grafik penjualan bulanan">
        <header class="domain-cmd-head">
          <h5 class="domain-cmd-title">
            <AppIcon name="chart" :size="15" />
            <span>Tren Penjualan 12 Bulan</span>
          </h5>
          <span v-if="chartMeta" class="domain-cmd-meta">{{ chartMeta }}</span>
        </header>
        <SalesMonthlyChart :points="props.data.monthly_sales" :currency="currency" />
      </section>

      <section class="domain-cmd-panel domain-briefing-panel" aria-label="Briefing agent">
        <header class="domain-cmd-head">
          <h5 class="domain-cmd-title">
            <AppIcon name="sparkle" :size="15" />
            <span>Briefing Agent</span>
          </h5>
          <span v-if="scanMeta" class="domain-cmd-meta">{{ scanMeta }}</span>
        </header>

        <p class="domain-briefing-headline">{{ props.data.briefing.headline }}</p>

        <ul v-if="props.data.briefing.highlights.length" class="domain-briefing-highlights">
          <li v-for="(line, idx) in props.data.briefing.highlights" :key="idx">
            {{ line }}
          </li>
        </ul>

        <div v-if="props.data.briefing.detector_counts.length" class="domain-briefing-detectors">
          <span
            v-for="det in props.data.briefing.detector_counts"
            :key="det.rule_key"
            class="domain-detector-chip"
          >
            {{ formatDetectorChip(det) }}
          </span>
        </div>

        <p v-if="props.data.briefing.note" class="domain-briefing-note">
          <AppIcon name="bell" :size="13" />
          <span>{{ props.data.briefing.note }}</span>
        </p>
      </section>

      <section
        class="domain-cmd-panel domain-cmd-actions-panel"
        :aria-label="isFullMode ? 'Daftar semua tindakan' : 'Daftar tindakan prioritas'"
      >
        <header class="domain-cmd-head">
          <h5 class="domain-cmd-title">
            <AppIcon name="list" :size="15" />
            <span>{{ isFullMode ? 'Semua Tindakan' : 'Daftar Tindakan Prioritas' }}</span>
          </h5>
          <div class="domain-cmd-head-side">
            <span class="domain-cmd-meta">{{ actionsHeaderMeta }}</span>
            <button
              v-if="isFullMode"
              type="button"
              class="btn ghost domain-actions-back"
              @click="onCloseAllActions"
            >
              Kembali ke ringkasan
            </button>
          </div>
        </header>

        <div
          v-if="isFullMode"
          class="domain-actions-filters"
          role="group"
          aria-label="Filter grup tindakan"
        >
          <button
            v-for="opt in filterOptions"
            :key="opt.key"
            type="button"
            class="domain-filter-tab"
            :class="{ 'is-active': activeGroup === opt.key }"
            :aria-pressed="activeGroup === opt.key"
            :disabled="modules.salesActionsLoading"
            @click="onSelectGroup(opt.key)"
          >
            <span>{{ opt.label }}</span>
            <span class="domain-filter-count">{{ formatNumber(opt.count) }}</span>
          </button>
        </div>

        <ErrorState
          v-if="isFullMode && modules.salesActionsError"
          :message="modules.salesActionsError"
          :loading="modules.salesActionsLoading"
          container-class="domain-banner domain-error"
          button-class="btn ghost"
          @retry="onRetryActionsList"
        />

        <div
          v-else-if="isFullMode && modules.salesActionsLoading && !fullData"
          class="domain-cmd-state is-loading"
        >
          Memuat daftar tindakan…
        </div>

        <div v-else-if="!visibleActions.length" class="domain-cmd-empty">
          {{ emptyActionsMessage }}
        </div>

        <ul
          v-else
          class="domain-action-list"
          :class="{ 'is-updating': isFullMode && modules.salesActionsLoading }"
          role="list"
        >
          <li v-for="item in visibleActions" :key="item.id">
            <button
              type="button"
              class="domain-action-row"
              @click="onActionClick(item)"
            >
              <span class="domain-action-main">
                <span class="domain-action-badges">
                  <span
                    class="domain-badge-rule"
                    :class="item.priority_group === 'daily' ? 'is-daily' : 'is-analytic'"
                  >
                    {{ item.rule_label }}
                  </span>
                  <span v-if="item.is_demo" class="domain-badge-demo">[DEMO]</span>
                  <span class="domain-action-customer">{{ item.customer_name }}</span>
                </span>
                <span class="domain-action-ref">
                  {{ item.reference_doctype }} · {{ item.reference_name }}
                </span>
                <span v-if="item.summary" class="domain-action-summary">
                  {{ item.summary }}
                </span>
              </span>
              <span class="domain-action-side">
                <span class="domain-action-amount">{{ formatActionAmount(item.amount) }}</span>
                <span class="domain-action-timing">{{ item.timing || '—' }}</span>
              </span>
              <AppIcon name="chevron-right" :size="14" class="domain-action-chevron" />
            </button>
          </li>
        </ul>

        <div v-if="!isFullMode && activeCounts.all > 0" class="domain-actions-more">
          <button
            type="button"
            class="btn ghost domain-actions-more-btn"
            @click="onOpenAllActions"
          >
            <span>Lihat semua tindakan ({{ formatNumber(activeCounts.all) }})</span>
            <AppIcon name="chevron-right" :size="14" />
          </button>
        </div>

        <footer v-if="isFullMode && fullData && !modules.salesActionsError" class="domain-actions-foot">
          <span class="domain-actions-page-info">
            Halaman {{ formatNumber(currentPage) }} dari {{ formatNumber(Math.max(1, totalPages)) }} ·
            {{ formatNumber(activeTotal) }} item
          </span>
          <div class="domain-actions-pages">
            <button
              type="button"
              class="btn ghost domain-page-btn"
              :disabled="modules.salesActionsLoading || currentPage <= 1"
              aria-label="Halaman sebelumnya"
              @click="onGoToPage(currentPage - 1)"
            >
              Sebelumnya
            </button>
            <template v-for="slot in pageSlots" :key="slot.kind === 'page' ? slot.page : slot.key">
              <span v-if="slot.kind === 'ellipsis'" class="domain-page-ellipsis" aria-hidden="true">…</span>
              <button
                v-else
                type="button"
                class="btn ghost domain-page-btn"
                :class="{ 'is-active': slot.page === currentPage }"
                :aria-current="slot.page === currentPage ? 'page' : undefined"
                :disabled="modules.salesActionsLoading"
                @click="onGoToPage(slot.page)"
              >
                {{ formatNumber(slot.page) }}
              </button>
            </template>
            <button
              type="button"
              class="btn ghost domain-page-btn"
              :disabled="modules.salesActionsLoading || currentPage >= totalPages"
              aria-label="Halaman berikutnya"
              @click="onGoToPage(currentPage + 1)"
            >
              Berikutnya
            </button>
          </div>
        </footer>
      </section>
    </div>
  </section>
</template>
