<script setup lang="ts">
import { computed, onMounted, watch } from 'vue';
import { useBranchesStore } from '../../stores/branches';
import { useChatStore } from '../../stores/chat';
import { useModulesStore } from '../../stores/modules';
import { useUiStore } from '../../stores/ui';
import { useWindowManager } from '../../composables/useWindowManager';
import type { DomainCard } from '../../types';
import { formatCurrency, formatNumber } from '../../utils/format';
import { currentBrand } from '../../utils/theme';
import fintoAnalyzeDataImg from '../../assets/branding/finto-analyze-data-transparent.png';
import AgentAvatar from '../base/AgentAvatar.vue';
import AppIcon from '../base/AppIcon.vue';
import ErrorState from '../base/ErrorState.vue';
import DomainCommandSection from './DomainCommandSection.vue';

const isFintoBrand = computed(() => currentBrand.value === 'finto');

const props = defineProps<{ domainKey: string }>();

const modules = useModulesStore();
const branches = useBranchesStore();
const chat = useChatStore();
const ui = useUiStore();
const wm = useWindowManager();

const entry = computed(() => modules.domainDataFor(props.domainKey));
const meta = computed(() => entry.value?.domain ?? modules.domainByKey(props.domainKey) ?? null);
const loading = computed(() => modules.isDomainLoadingKey(props.domainKey));
const error = computed(() => modules.domainErrorFor(props.domainKey));

const hasCommandCenter = computed(() => props.domainKey === 'sales');
const domainWindow = computed(
  () => wm.windows.find((w) => w.id === `domain:${props.domainKey}`) ?? null,
);
const isWindowVisibleAndActive = computed(() => {
  const win = domainWindow.value;
  return !!win && !win.min && wm.activeId.value === win.id;
});
const isWindowOpenAndVisible = computed(() => {
  const win = domainWindow.value;
  return !!win && !win.min;
});
const commandCenter = computed(() =>
  hasCommandCenter.value ? modules.salesCommandCenter : null,
);
const commandCenterLoading = computed(() =>
  hasCommandCenter.value ? modules.salesCommandCenterLoading : false,
);
const commandCenterError = computed(() =>
  hasCommandCenter.value ? modules.salesCommandCenterError : '',
);
const isRefreshing = computed(() => loading.value || commandCenterLoading.value);

const cards = computed<DomainCard[]>(() => entry.value?.cards ?? []);
const domainModules = computed(() => entry.value?.modules ?? []);
const branch = computed(() => branches.byKey(props.domainKey));
const branchName = computed(() => branch.value?.name ?? meta.value?.label ?? props.domainKey);
const branchSuggestions = computed(() =>
  branch.value ? branches.suggestions(branch.value.key, 2) : [],
);

function formatCard(card: DomainCard): string {
  if (card.format === 'currency') {
    return formatCurrency(card.value, card.currency || entry.value?.company.currency);
  }
  if (card.format === 'percent') {
    return `${formatNumber(card.value)}%`;
  }
  return formatNumber(card.value);
}

function formatDelta(delta: number): string {
  const abs = Math.abs(delta).toLocaleString('id-ID', { maximumFractionDigits: 2 });
  if (delta > 0) return `+${abs}%`;
  if (delta < 0) return `-${abs}%`;
  return '0%';
}

function deltaClass(delta: number): string {
  if (delta > 0) return 'is-up';
  if (delta < 0) return 'is-down';
  return 'is-flat';
}

function onCardClick(card: DomainCard) {
  if (!card.action) return;
  const filters = card.action.filters;
  void modules.openModule(
    card.action.module,
    filters && Object.keys(filters).length > 0 ? { filters } : undefined,
  );
}

function breakdownTooltip(card: DomainCard): string | undefined {
  const b = card.breakdown;
  if (!b) return undefined;
  const parts = [
    `Penuh: ${formatNumber(b.full_success)}`,
    `Sebagian: ${formatNumber(b.partial_success)}`,
    `Tidak konversi: ${formatNumber(b.no_conversion)}`,
    `Menunggu: ${formatNumber(b.pending_count)}`,
  ];
  if (b.qty_conversion_percent !== null) {
    parts.push(`Qty: ${formatNumber(b.qty_conversion_percent)}%`);
  }
  return parts.join(' · ');
}

function loadDomain(key: string) {
  if (!modules.domainDataFor(key) && !modules.isDomainLoadingKey(key)) {
    void modules.refreshDomain(key);
  }
  if (hasCommandCenter.value) {
    if (!modules.salesCommandCenter && !modules.salesCommandCenterLoading) {
      void modules.refreshSalesCommandCenter();
    }
    void chat.clearProactiveUnread();
  }
}

async function onRefresh() {
  const tasks: Promise<unknown>[] = [modules.refreshDomain(props.domainKey)];
  if (hasCommandCenter.value) {
    tasks.push(modules.refreshSalesCommandCenter(true));
    void chat.clearProactiveUnread();
  }
  await Promise.all(tasks);
}

function onRetryCommandCenter() {
  if (!hasCommandCenter.value) return;
  void modules.refreshSalesCommandCenter(true);
}

function onAsk(prompt?: string) {
  if (branch.value) {
    branches.selectBranch(branch.value.key);
  }
  ui.openAgent();
  if (prompt && branch.value) {
    void chat.send(branch.value.key, prompt);
  }
}

watch(
  () => props.domainKey,
  (key) => {
    loadDomain(key);
  },
);

watch(
  [isWindowVisibleAndActive, isWindowOpenAndVisible, () => chat.proactiveUnreadCount, hasCommandCenter],
  ([visibleActive, openVisible, unreadCount, isSales]) => {
    if (!isSales || unreadCount <= 0) return;
    if (visibleActive || openVisible) {
      void chat.clearProactiveUnread();
    }
  },
);

onMounted(() => {
  loadDomain(props.domainKey);
});
</script>

<template>
  <div class="domain-win">
    <header class="domain-head">
      <div class="domain-title">
        <span
          class="tile sm"
          :style="{ background: `var(--${meta?.color_token || 'domain-' + props.domainKey})` }"
        >
          <AppIcon :name="meta?.icon || 'tag'" :size="13" />
        </span>
        <div>
          <h4>{{ meta?.label || props.domainKey }}</h4>
          <small>Bidang · Baca saja</small>
        </div>
      </div>
      <button
        class="domain-refresh"
        type="button"
        :disabled="isRefreshing"
        aria-label="Muat ulang bidang"
        @click="onRefresh"
      >
        <AppIcon name="refresh" :size="14" :class="{ spin: isRefreshing }" />
        <span>{{ isRefreshing ? 'Memuat…' : 'Refresh' }}</span>
      </button>
    </header>

    <ErrorState
      v-if="error"
      :message="error"
      :loading="loading"
      container-class="domain-banner domain-error"
      button-class="btn ghost"
      @retry="onRefresh"
    />

    <div v-else-if="loading && !entry" class="domain-state is-loading">Memuat data bidang…</div>

    <template v-else-if="entry">
      <section v-if="cards.length" class="domain-cards" aria-label="Ringkasan bidang">
        <template v-for="card in cards" :key="card.key">
          <button
            v-if="card.action"
            type="button"
            class="domain-card is-clickable"
            @click="onCardClick(card)"
          >
            <span class="domain-card-top">
              <span class="domain-card-label">{{ card.label }}</span>
              <span class="domain-card-cue" aria-hidden="true">
                <AppIcon name="chevron-right" :size="13" />
              </span>
            </span>
            <span class="domain-card-main">
              <span class="domain-card-value">{{ formatCard(card) }}</span>
              <span
                v-if="typeof card.delta_percent === 'number'"
                class="domain-card-delta"
                :class="deltaClass(card.delta_percent)"
              >
                {{ formatDelta(card.delta_percent) }}
              </span>
              <span
                v-else-if="card.delta_percent === null && card.previous_value !== undefined"
                class="domain-card-delta is-flat"
              >
                Periode lalu 0
              </span>
            </span>
            <span
              v-if="card.breakdown"
              class="domain-card-breakdown"
              :title="breakdownTooltip(card)"
            >
              <span>Penuh <b>{{ formatNumber(card.breakdown.full_success) }}</b></span>
              <span>Sebagian <b>{{ formatNumber(card.breakdown.partial_success) }}</b></span>
              <span>Tidak konversi <b>{{ formatNumber(card.breakdown.no_conversion) }}</b></span>
              <span>Menunggu <b>{{ formatNumber(card.breakdown.pending_count) }}</b></span>
              <span v-if="card.breakdown.qty_conversion_percent !== null">
                Qty <b>{{ formatNumber(card.breakdown.qty_conversion_percent) }}%</b>
              </span>
            </span>
          </button>

          <article v-else class="domain-card">
            <span class="domain-card-top">
              <span class="domain-card-label">{{ card.label }}</span>
            </span>
            <span class="domain-card-main">
              <span class="domain-card-value">{{ formatCard(card) }}</span>
              <span
                v-if="typeof card.delta_percent === 'number'"
                class="domain-card-delta"
                :class="deltaClass(card.delta_percent)"
              >
                {{ formatDelta(card.delta_percent) }}
              </span>
              <span
                v-else-if="card.delta_percent === null && card.previous_value !== undefined"
                class="domain-card-delta is-flat"
              >
                Periode lalu 0
              </span>
            </span>
            <span
              v-if="card.breakdown"
              class="domain-card-breakdown"
              :title="breakdownTooltip(card)"
            >
              <span>Penuh <b>{{ formatNumber(card.breakdown.full_success) }}</b></span>
              <span>Sebagian <b>{{ formatNumber(card.breakdown.partial_success) }}</b></span>
              <span>Tidak konversi <b>{{ formatNumber(card.breakdown.no_conversion) }}</b></span>
              <span>Menunggu <b>{{ formatNumber(card.breakdown.pending_count) }}</b></span>
              <span v-if="card.breakdown.qty_conversion_percent !== null">
                Qty <b>{{ formatNumber(card.breakdown.qty_conversion_percent) }}%</b>
              </span>
            </span>
          </article>
        </template>
      </section>
      <div v-else class="empty-note">
        <img v-if="isFintoBrand" class="empty-mascot-sm" :src="fintoAnalyzeDataImg" alt="Fino" />
        <div>Belum ada kartu KPI.</div>
      </div>

      <DomainCommandSection
        v-if="hasCommandCenter"
        section="overview"
        :data="commandCenter"
        :loading="commandCenterLoading"
        :error="commandCenterError"
        @retry="onRetryCommandCenter"
      />

      <h3 class="sec">Shortcuts</h3>
      <div v-if="domainModules.length" class="domain-shortcuts">
        <button
          v-for="m in domainModules"
          :key="m.key"
          class="domain-shortcut"
          type="button"
          @click="modules.openModule(m.key)"
        >
          <AppIcon :name="m.icon || 'file'" :size="16" />
          <span>{{ m.label }}</span>
          <em>{{ formatNumber(m.row_count) }}</em>
        </button>
      </div>
      <div v-else class="empty-note">
        <img v-if="isFintoBrand" class="empty-mascot-sm" :src="fintoAnalyzeDataImg" alt="Fino" />
        <div>Belum ada modul tersedia.</div>
      </div>

      <div class="domain-ask">
        <AgentAvatar :branch-key="branch?.key ?? props.domainKey" :name="branchName" />
        <div class="domain-ask-text">
          <b>{{ branchName }}</b> memahami bidang ini.
        </div>
        <div v-if="branchSuggestions.length" class="domain-ask-prompts">
          <button
            v-for="p in branchSuggestions"
            :key="p"
            class="chip"
            type="button"
            @click="onAsk(p)"
          >
            {{ p }}
          </button>
        </div>
        <button class="btn agent" type="button" @click="onAsk()">
          <AppIcon name="sparkle" :size="14" />
          <span>Tanya agent</span>
        </button>
      </div>

      <DomainCommandSection
        v-if="hasCommandCenter"
        section="actions"
        :data="commandCenter"
        :loading="commandCenterLoading"
        :error="commandCenterError"
        @retry="onRetryCommandCenter"
      />
    </template>
  </div>
</template>
