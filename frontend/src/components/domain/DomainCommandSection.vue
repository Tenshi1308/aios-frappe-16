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
import {
  formatCompactCurrency,
  formatCurrency,
  formatDateTime,
  formatNumber,
} from '../../utils/format';
import AppIcon from '../base/AppIcon.vue';
import ErrorState from '../base/ErrorState.vue';
import PaginationBar from '../base/PaginationBar.vue';
import SalesMonthlyChart from './SalesMonthlyChart.vue';

const SUMMARY_DAILY_LIMIT = 5;

const props = withDefaults(
  defineProps<{
    data: SalesCommandCenterData | null;
    loading: boolean;
    error: string;
    section?: 'overview' | 'actions' | 'all';
  }>(),
  {
    section: 'all',
  },
);

const emit = defineEmits<{
  retry: [];
}>();

const modules = useModulesStore();

const showOverview = computed(() => props.section === 'all' || props.section === 'overview');
const showActions = computed(() => props.section === 'all' || props.section === 'actions');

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

const filterOptions = computed(() => [
  { key: 'all' as const, label: 'Semua', count: activeCounts.value.all },
  { key: 'daily' as const, label: 'Harian', count: activeCounts.value.daily },
  { key: 'analytic' as const, label: 'Analitik', count: activeCounts.value.analytic },
]);

const emptyActionsMessage = computed(() => {
  if (isFullMode.value) {
    return 'Belum ada tindakan pada grup ini.';
  }
  if (activeCounts.value.analytic > 0) {
    return `Belum ada tindakan harian mendesak; tersedia ${formatNumber(activeCounts.value.analytic)} sinyal analitik.`;
  }
  return 'Belum ada temuan atau tindakan yang perlu ditindaklanjuti saat ini.';
});

function formatDetectorChipFull(det: CommandCenterDetectorCount): string {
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
    void modules.openDocument(item.target.module, item.target.name, {
      summary: item.summary,
      ruleLabel: item.rule_label,
      timing: item.timing,
    });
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
  <section class="domain-cmd" :aria-label="props.section === 'actions' ? 'Daftar tindakan sales' : 'Pusat komando bidang'">
    <template v-if="showOverview">
      <ErrorState
        v-if="props.error"
        :message="props.error"
        :loading="props.loading"
        container-class="domain-banner domain-error"
        button-class="btn ghost"
        @retry="emit('retry')"
      />

      <div v-else-if="props.loading && !props.data" class="domain-cmd-state is-loading">
        Memuat grafik dan briefing…
      </div>

      <div v-else-if="props.data" class="domain-command-grid">
        <section class="domain-cmd-panel domain-chart-panel" aria-label="Grafik penjualan bulanan">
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
              :title="formatDetectorChipFull(det)"
            >
              <span class="domain-detector-label">{{ det.label }}</span>
              <span class="domain-detector-val">
                {{ formatNumber(det.count) }}<template v-if="det.total_value > 0"> · {{ formatCompactCurrency(det.total_value, currency) }}</template>
              </span>
            </span>
          </div>

          <p v-if="props.data.briefing.note" class="domain-briefing-note">
            <AppIcon name="bell" :size="13" />
            <span>{{ props.data.briefing.note }}</span>
          </p>
        </section>
      </div>
    </template>

    <section
      v-if="showActions && props.data && !props.error"
      class="domain-cmd-actions-section"
      :aria-label="isFullMode ? 'Daftar semua tindakan' : 'Daftar tindakan prioritas'"
    >
      <header class="domain-cmd-head">
        <div class="domain-cmd-head-left">
          <h5 class="domain-cmd-title">
            <AppIcon name="list" :size="15" />
            <span>{{ isFullMode ? 'Semua Tindakan' : 'Daftar Tindakan Prioritas' }}</span>
          </h5>
          <span class="domain-cmd-total-badge" aria-label="Total tindakan">
            {{ formatNumber(activeCounts.all) }}
          </span>
          <span class="domain-cmd-meta">Baca saja</span>
        </div>
        <div class="domain-cmd-head-right">
          <button
            v-if="isFullMode"
            type="button"
            class="btn ghost domain-actions-toggle-btn"
            @click="onCloseAllActions"
          >
            Kembali ke ringkasan
          </button>
          <button
            v-else-if="activeCounts.all > 0"
            type="button"
            class="btn ghost domain-actions-toggle-btn"
            @click="onOpenAllActions"
          >
            Lihat semua tindakan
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
                <span class="domain-action-ref">{{ item.reference_name }}</span>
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

      <PaginationBar
        v-if="isFullMode && fullData && !modules.salesActionsError && activeTotal > 0"
        :page="currentPage"
        :total-pages="totalPages"
        :loading="modules.salesActionsLoading"
        aria-label="Navigasi halaman tindakan"
        @change="onGoToPage"
      />
    </section>
  </section>
</template>
