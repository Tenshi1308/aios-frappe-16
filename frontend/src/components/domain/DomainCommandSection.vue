<script setup lang="ts">
import { computed } from 'vue';
import { useModulesStore } from '../../stores/modules';
import type {
  CommandActionItem,
  CommandCenterDetectorCount,
  SalesCommandCenterData,
} from '../../types';
import { formatCurrency, formatDateTime, formatNumber } from '../../utils/format';
import AppIcon from '../base/AppIcon.vue';
import ErrorState from '../base/ErrorState.vue';
import SalesMonthlyChart from './SalesMonthlyChart.vue';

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

const actionGroups = computed(() => {
  const items = props.data?.actions ?? [];
  const daily = items.filter((item) => item.priority_group === 'daily');
  const analytic = items.filter((item) => item.priority_group === 'analytic');
  return [
    { key: 'daily', label: 'Tindakan Harian', items: daily },
    { key: 'analytic', label: 'Sinyal Analitik', items: analytic },
  ].filter((group) => group.items.length > 0);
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
        aria-label="Daftar tindakan prioritas"
      >
        <header class="domain-cmd-head">
          <h5 class="domain-cmd-title">
            <AppIcon name="list" :size="15" />
            <span>Daftar Tindakan Prioritas</span>
          </h5>
          <span class="domain-cmd-meta">
            {{ formatNumber(props.data.actions.length) }} item · Baca saja
          </span>
        </header>

        <div v-if="!actionGroups.length" class="domain-cmd-empty">
          Belum ada temuan atau tindakan yang perlu ditindaklanjuti saat ini.
        </div>

        <div v-else class="domain-action-groups">
          <div v-for="group in actionGroups" :key="group.key" class="domain-action-group">
            <div class="domain-action-group-head">
              <span>{{ group.label }}</span>
              <span>{{ formatNumber(group.items.length) }}</span>
            </div>
            <ul class="domain-action-list" role="list">
              <li v-for="item in group.items" :key="item.id">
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
          </div>
        </div>
      </section>
    </div>
  </section>
</template>
