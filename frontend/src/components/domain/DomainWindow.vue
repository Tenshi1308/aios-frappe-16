<script setup lang="ts">
import { computed, onMounted, watch } from 'vue';
import { isImageFormat } from '../../api/chat';
import { useBranchesStore } from '../../stores/branches';
import { useChatStore } from '../../stores/chat';
import { useModulesStore } from '../../stores/modules';
import { useUiStore } from '../../stores/ui';
import { useWindowManager } from '../../composables/useWindowManager';
import type { DomainCard, FileEntry } from '../../types';
import { formatBytes, formatCurrency, formatNumber } from '../../utils/format';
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
const isMarketingDomain = computed(() => props.domainKey === 'marketing');
const marketingPosters = computed<FileEntry[]>(() => {
  if (!isMarketingDomain.value) return [];
  return chat.myFiles.filter(
    (file) =>
      file.branch === 'marketing' &&
      isImageFormat(file.format) &&
      !!file.message_role &&
      file.message_role !== 'user',
  );
});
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
const isRefreshing = computed(
  () => loading.value || commandCenterLoading.value || (isMarketingDomain.value && chat.myFilesLoading),
);

const cards = computed<DomainCard[]>(() => entry.value?.cards ?? []);
const domainModules = computed(() => entry.value?.modules ?? []);
const branch = computed(() => branches.byKey(props.domainKey));
const branchName = computed(() => branch.value?.name ?? meta.value?.label ?? props.domainKey);
const branchSuggestions = computed(() =>
  branch.value ? branches.suggestions(branch.value.key, 2) : [],
);

function formatCard(card: DomainCard): string {
  if (card.value === null) return '—';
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
  if (key === 'marketing' && !chat.myFilesLoading) {
    void chat.loadMyFiles();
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
  if (isMarketingDomain.value) {
    tasks.push(chat.loadMyFiles());
  }
  if (hasCommandCenter.value) {
    tasks.push(modules.refreshSalesCommandCenter(true));
    void chat.clearProactiveUnread();
  }
  await Promise.all(tasks);
}

function openPosterArtifact(poster: FileEntry) {
  chat.openArtifact({
    type: 'FILE',
    file_id: poster.file_id,
    file_name: poster.file_name,
    file_url: poster.file_url,
    format: poster.format,
    size: poster.file_size,
    conversation_id: poster.conversation_id,
  });
}

function fmtPosterDate(value: string): string {
  if (!value) return '';
  const d = new Date(value.replace(' ', 'T'));
  if (Number.isNaN(d.getTime())) return value;
  return d.toLocaleString('id-ID', { day: 'numeric', month: 'short', year: 'numeric' });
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
          <small>{{ isMarketingDomain ? 'Studio Konten & Poster' : 'Bidang · Baca saja' }}</small>
        </div>
      </div>
      <button
        class="desk-refresh"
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
      container-class="desk-error"
      button-class="btn ghost"
      @retry="onRefresh"
    />

    <div v-else-if="loading && !entry" class="desk-state is-loading">Memuat data bidang…</div>

    <template v-else-if="entry">
      <template v-if="isMarketingDomain">
        <div class="domain-ask mkt-hero">
          <AgentAvatar :branch-key="branch?.key ?? props.domainKey" :name="branchName" />
          <div class="domain-ask-text">
            <b>Studio Poster Marketing</b>
            <div class="mkt-hero-sub">
              Susun ide konten, unggah foto produk, setujui Design Plan, lalu buat poster bersama agent Marketing.
            </div>
          </div>
          <button class="btn agent" type="button" @click="onAsk()">
            <AppIcon name="sparkle" :size="14" />
            <span>Buat Poster Baru</span>
          </button>
        </div>

        <h3 class="sec">Galeri Poster</h3>
        <div v-if="chat.myFilesLoading && !marketingPosters.length" class="desk-state is-loading">
          Memuat galeri poster…
        </div>
        <div v-else-if="chat.myFilesError" class="desk-error">{{ chat.myFilesError }}</div>
        <div v-else-if="marketingPosters.length" class="mkt-gallery">
          <article
            v-for="poster in marketingPosters"
            :key="poster.file_id || poster.file_url"
            class="mkt-poster-card"
          >
            <button
              type="button"
              class="mkt-poster-preview"
              :title="`Buka ${poster.file_name}`"
              @click="openPosterArtifact(poster)"
            >
              <img :src="poster.file_url" :alt="poster.file_name" class="mkt-poster-thumb" loading="lazy" />
            </button>
            <div class="mkt-poster-meta">
              <b class="mkt-poster-name" :title="poster.file_name">{{ poster.file_name }}</b>
              <small class="mkt-poster-sub">
                {{ formatBytes(poster.file_size) }}
                <template v-if="poster.creation"> · {{ fmtPosterDate(poster.creation) }}</template>
              </small>
            </div>
            <div class="mkt-poster-actions">
              <button type="button" class="btn ghost" @click="openPosterArtifact(poster)">Pratinjau</button>
              <a class="btn ghost" :href="poster.file_url" :download="poster.file_name">Unduh</a>
            </div>
          </article>
        </div>
        <div v-else class="empty-note">
          <img v-if="isFintoBrand" class="empty-mascot-sm" :src="fintoAnalyzeDataImg" alt="Fino" />
          <div>Belum ada poster yang dibuat. Klik "Buat Poster Baru" untuk memulai.</div>
        </div>
      </template>

      <template v-else>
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
              <span>Seb. <b>{{ formatNumber(card.breakdown.partial_success) }}</b></span>
              <span>Tdk konv. <b>{{ formatNumber(card.breakdown.no_conversion) }}</b></span>
              <span>Tunggu <b>{{ formatNumber(card.breakdown.pending_count) }}</b></span>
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
              <span>Seb. <b>{{ formatNumber(card.breakdown.partial_success) }}</b></span>
              <span>Tdk konv. <b>{{ formatNumber(card.breakdown.no_conversion) }}</b></span>
              <span>Tunggu <b>{{ formatNumber(card.breakdown.pending_count) }}</b></span>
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
    </template>
  </div>
</template>
