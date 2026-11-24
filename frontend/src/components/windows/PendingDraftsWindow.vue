<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { useChatStore } from '../../stores/chat';
import { useModulesStore } from '../../stores/modules';
import { useWindowManager } from '../../composables/useWindowManager';
import type { DraftListStatus, PendingDraft } from '../../types';
import { formatDateTime } from '../../utils/format';
import AppIcon from '../base/AppIcon.vue';
import ErrorState from '../base/ErrorState.vue';

const chat = useChatStore();
const modules = useModulesStore();
const wm = useWindowManager();

type HistorySubFilter = 'ALL' | 'APPROVED' | 'EXECUTED' | 'REJECTED';

const activeFilter = ref<DraftListStatus>('PENDING_APPROVAL');
const historySubFilter = ref<HistorySubFilter>('ALL');
const confirmingCloseId = ref<string | null>(null);
const closingId = ref<string | null>(null);
const closeError = ref('');

const STATUS_LABELS: Record<string, string> = {
  PENDING_APPROVAL: 'Menunggu',
  APPROVED: 'Disetujui',
  EXECUTED: 'Dieksekusi',
  REJECTED: 'Ditolak',
  EXPIRED: 'Kedaluwarsa',
};

const visibleDrafts = computed(() => {
  if (activeFilter.value === 'EXPIRED') return chat.expiredDrafts;
  if (activeFilter.value === 'HISTORY') {
    if (historySubFilter.value === 'ALL') return chat.historyDrafts;
    return chat.historyDrafts.filter((d) => d.status === historySubFilter.value);
  }
  return chat.pendingDrafts;
});
const isLoading = computed(() => {
  if (activeFilter.value === 'EXPIRED') return chat.expiredDraftsLoading;
  if (activeFilter.value === 'HISTORY') return chat.historyDraftsLoading;
  return chat.pendingDraftsLoading;
});
const loadError = computed(() => {
  if (activeFilter.value === 'EXPIRED') return chat.expiredDraftsError;
  if (activeFilter.value === 'HISTORY') return chat.historyDraftsError;
  return chat.pendingDraftsError;
});

function statusLabel(status: string): string {
  return STATUS_LABELS[status] ?? status;
}

async function openExecutedDocument(d: PendingDraft) {
  if (!d.document_doctype || !d.document_name) return;
  if (!modules.bootstrapped) {
    await modules.loadBootstrap();
  }
  const targetDoctype = d.document_doctype.trim().toLowerCase();
  const matched = modules.modules.find(
    (mod) => mod.doctype.trim().toLowerCase() === targetDoctype,
  );
  if (matched?.has_detail) {
    await modules.openDocument(matched.key, d.document_name);
    return;
  }
  if (matched) {
    await modules.openModule(matched.key, { filters: { name: d.document_name } });
    return;
  }
  openCard(d.name);
}

function isRowExpired(d: PendingDraft): boolean {
  if (d.status === 'EXPIRED') return true;
  if (typeof d.expired === 'boolean') return d.expired;
  if (!d.expires_at) return false;
  const normalized =
    d.expires_at.includes(' ') && !d.expires_at.includes('T')
      ? d.expires_at.replace(' ', 'T')
      : d.expires_at;
  const ms = Date.parse(normalized);
  return !Number.isNaN(ms) && ms <= Date.now();
}

function selectFilter(status: DraftListStatus) {
  if (activeFilter.value === status) return;
  activeFilter.value = status;
  confirmingCloseId.value = null;
  closeError.value = '';
  void chat.loadPendingDrafts(status);
}

function reloadActive() {
  closeError.value = '';
  void chat.loadPendingDrafts(activeFilter.value);
}

function openCard(name: string) {
  wm.open(`approval:${name}`, 'Persetujuan Aksi');
}

async function confirmClose(name: string) {
  closingId.value = name;
  closeError.value = '';
  try {
    await chat.closeDraft(name);
    confirmingCloseId.value = null;
  } catch (err) {
    closeError.value =
      err instanceof Error && err.message.trim()
        ? err.message
        : `Draf ${name} tidak dapat ditutup.`;
  } finally {
    closingId.value = null;
  }
}

onMounted(() => {
  void chat.loadPendingDrafts(activeFilter.value);
});
</script>

<template>
  <div class="pending-drafts">
    <div class="pd-head">
      <span>Draft menunggu persetujuanmu — aksi tulis ke ERPNext hanya jalan setelah kamu setujui.</span>
      <button
        type="button"
        class="icon-btn"
        aria-label="Muat ulang daftar"
        :disabled="isLoading"
        @click="reloadActive()"
      >
        <AppIcon name="history" :size="15" />
      </button>
    </div>

    <div class="pd-tabs" role="tablist" aria-label="Filter status persetujuan">
      <button
        id="pd-tab-pending"
        type="button"
        role="tab"
        class="pd-tab"
        :aria-selected="activeFilter === 'PENDING_APPROVAL'"
        @click="selectFilter('PENDING_APPROVAL')"
      >
        Menunggu
      </button>
      <button
        id="pd-tab-expired"
        type="button"
        role="tab"
        class="pd-tab"
        :aria-selected="activeFilter === 'EXPIRED'"
        @click="selectFilter('EXPIRED')"
      >
        Kedaluwarsa
      </button>
      <button
        id="pd-tab-history"
        type="button"
        role="tab"
        class="pd-tab"
        :aria-selected="activeFilter === 'HISTORY'"
        @click="selectFilter('HISTORY')"
      >
        Riwayat
      </button>
    </div>

    <div v-if="activeFilter === 'HISTORY'" class="pd-subfilters" role="group" aria-label="Filter riwayat draft">
      <button
        type="button"
        class="pd-subfilter"
        :class="{ on: historySubFilter === 'ALL' }"
        @click="historySubFilter = 'ALL'"
      >
        Semua
      </button>
      <button
        type="button"
        class="pd-subfilter"
        :class="{ on: historySubFilter === 'APPROVED' }"
        @click="historySubFilter = 'APPROVED'"
      >
        Disetujui
      </button>
      <button
        type="button"
        class="pd-subfilter"
        :class="{ on: historySubFilter === 'EXECUTED' }"
        @click="historySubFilter = 'EXECUTED'"
      >
        Dieksekusi
      </button>
      <button
        type="button"
        class="pd-subfilter"
        :class="{ on: historySubFilter === 'REJECTED' }"
        @click="historySubFilter = 'REJECTED'"
      >
        Ditolak
      </button>
    </div>

    <div v-if="closeError" class="pd-error" role="alert">
      <span>{{ closeError }}</span>
    </div>

    <div
      role="tabpanel"
      :aria-labelledby="
        activeFilter === 'EXPIRED'
          ? 'pd-tab-expired'
          : activeFilter === 'HISTORY'
            ? 'pd-tab-history'
            : 'pd-tab-pending'
      "
      class="pd-panel"
    >
      <div v-if="isLoading" class="pd-empty is-loading">
        Memuat draft…
      </div>
      <ErrorState
        v-else-if="loadError"
        :message="loadError"
        :loading="isLoading"
        container-class="pd-error"
        button-class="pd-retry"
        @retry="reloadActive()"
      />
      <div v-else-if="!visibleDrafts.length" class="pd-empty">
        {{
          activeFilter === 'EXPIRED'
            ? 'Tidak ada draft yang kedaluwarsa.'
            : activeFilter === 'HISTORY'
              ? 'Belum ada riwayat draft pada filter ini.'
              : 'Tidak ada draft yang menunggu persetujuan.'
        }}
      </div>
      <div v-else class="pd-table-wrap">
        <table class="pd-table">
          <thead>
            <tr>
              <th>Tipe</th>
              <th>Nama</th>
              <th>Cabang</th>
              <th>Dibuat</th>
              <th>Kedaluwarsa</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="d in visibleDrafts"
              :key="d.name"
              class="pd-row-clickable"
              tabindex="0"
              @click="openCard(d.name)"
              @keydown.enter.prevent="openCard(d.name)"
            >
              <td>{{ d.type }}</td>
              <td>
                <button
                  type="button"
                  class="pd-row-main"
                  @click.stop="openCard(d.name)"
                >
                  <b>{{ d.name }}</b>
                </button>
              </td>
              <td>{{ d.branch || '—' }}</td>
              <td class="pd-date-cell">{{ formatDateTime(d.creation) }}</td>
              <td class="pd-date-cell">{{ d.expires_at ? formatDateTime(d.expires_at) : '—' }}</td>
              <td>
                <div class="pd-status-cell">
                  <span v-if="isRowExpired(d) && d.status === 'PENDING_APPROVAL'" class="pd-expired-badge">Kedaluwarsa</span>
                  <span v-else class="pd-status-tag" :class="d.status.toLowerCase()">
                    {{ statusLabel(d.status) }}
                  </span>
                  <button
                    v-if="d.status === 'EXECUTED' && d.document_doctype && d.document_name"
                    type="button"
                    class="pd-doc-link"
                    @click.stop="openExecutedDocument(d)"
                  >
                    <AppIcon name="file" :size="12" />
                    <span>{{ d.document_doctype }} · {{ d.document_name }}</span>
                  </button>
                  <div v-if="d.status === 'PENDING_APPROVAL' && isRowExpired(d)" class="pd-row-actions" @click.stop>
                    <Transition name="t-pop" mode="out-in">
                      <div v-if="confirmingCloseId === d.name" key="confirm" class="pd-row-actions">
                        <button
                          type="button"
                          class="pd-action-btn confirm"
                          :disabled="closingId === d.name"
                          :aria-label="`Konfirmasi tutup draf ${d.name}`"
                          @click="confirmClose(d.name)"
                        >
                          {{ closingId === d.name ? 'Menutup…' : 'Konfirmasi Tutup' }}
                        </button>
                        <button
                          type="button"
                          class="pd-action-btn"
                          :disabled="closingId === d.name"
                          @click="confirmingCloseId = null"
                        >
                          Batal
                        </button>
                      </div>
                      <button
                        v-else
                        key="close"
                        type="button"
                        class="pd-action-btn"
                        :disabled="closingId !== null"
                        :aria-label="`Tutup draf ${d.name}`"
                        @click="confirmingCloseId = d.name"
                      >
                        Tutup
                      </button>
                    </Transition>
                  </div>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>

<style scoped>
.pending-drafts {
  display: flex;
  flex-direction: column;
  gap: var(--space-8);
  height: 100%;
  overflow: auto;
}
.pd-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-8);
  color: var(--muted);
  font-size: var(--fs-12);
}
.pd-tabs {
  display: flex;
  gap: var(--space-4);
  border-bottom: 1px solid var(--line);
}
.pd-tab {
  position: relative;
  min-block-size: 28px;
  padding: var(--space-4) var(--space-10);
  border: none;
  background: transparent;
  color: var(--muted);
  font: inherit;
  font-size: var(--fs-12);
  cursor: pointer;
  transition: color var(--dur-15) ease;
}
.pd-tab:hover {
  color: var(--fg);
}
.pd-tab[aria-selected='true'] {
  color: var(--fg);
}
.pd-tab::after {
  content: '';
  position: absolute;
  left: 50%;
  bottom: 0;
  width: 0;
  border-block-end: 2px solid var(--accent);
  transform: translateX(-50%);
  transition: width var(--dur-15) ease;
}
.pd-tab[aria-selected='true']::after {
  width: 100%;
}
.pd-subfilters {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-6);
}
.pd-subfilter {
  padding: var(--space-3) var(--space-10);
  border: 1px solid var(--line);
  border-radius: var(--radius-pill);
  background: var(--surface-2);
  color: var(--muted);
  font: inherit;
  font-size: var(--fs-11-5);
  font-weight: var(--fw-600);
  cursor: pointer;
  transition:
    background var(--dur-15) ease,
    border-color var(--dur-15) ease,
    color var(--dur-15) ease,
    transform var(--dur-12) ease;
}
.pd-subfilter:active {
  transform: scale(0.97);
}
.pd-subfilter:hover {
  color: var(--fg);
  background: var(--hover);
}
.pd-subfilter.on {
  background: var(--accent-soft);
  border-color: var(--accent);
  color: var(--fg);
}
.pd-doc-link {
  display: inline-flex;
  align-items: center;
  gap: var(--space-4);
  padding: var(--space-4) var(--space-8);
  border: 1px solid var(--line);
  border-radius: var(--radius-6);
  background: var(--surface);
  color: var(--fg);
  font: inherit;
  font-size: var(--fs-11-5);
  font-weight: var(--fw-600);
  text-decoration: none;
  white-space: nowrap;
  cursor: pointer;
  transition: background var(--dur-15) ease, transform var(--dur-12) ease;
}
.pd-doc-link:hover {
  background: var(--hover);
}
.pd-doc-link:active {
  transform: scale(0.97);
}
.pd-tab:focus-visible,
.pd-row-main:focus-visible,
.pd-action-btn:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}
.pd-panel {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  gap: var(--space-8);
}
.pd-table-wrap {
  flex: 1;
  min-height: 0;
  overflow: auto;
  border: 1px solid var(--line);
  border-radius: var(--radius-10);
  background: var(--surface);
}
.pd-table {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--fs-12-5);
}
.pd-table th,
.pd-table td {
  padding: var(--space-8) var(--space-10);
  border-bottom: 1px solid var(--line);
  text-align: left;
  vertical-align: middle;
  white-space: nowrap;
}
.pd-table th {
  position: sticky;
  top: 0;
  background: var(--surface-2);
  color: var(--muted);
  font-size: var(--fs-11);
  text-transform: uppercase;
  letter-spacing: 0.04em;
  font-weight: var(--fw-700);
}
.pd-row-clickable {
  cursor: pointer;
  transition: background var(--dur-15) ease;
}
.pd-row-clickable:hover,
.pd-row-clickable:focus-visible {
  background: var(--hover);
  outline: none;
}
.pd-date-cell {
  font-size: var(--fs-11-5);
  color: var(--muted);
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}
.pd-status-cell {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--space-6);
}
.pd-error {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-8);
  padding: var(--space-8) var(--space-12);
  border: 1px solid var(--bad);
  border-radius: var(--radius-8);
  background: var(--bad-soft);
  color: var(--bad);
  font-size: var(--fs-12);
  animation: errorShake var(--dur-30) ease-in-out;
}
.pd-retry {
  display: inline-flex;
  align-items: center;
  padding: var(--space-4) var(--space-8);
  border: 1px solid var(--line);
  border-radius: var(--radius-6);
  background: var(--surface-2);
  color: var(--fg);
  font-size: var(--fs-12);
  cursor: pointer;
  transition: background var(--dur-15) ease, opacity var(--dur-15) ease, transform var(--dur-12) ease;
}
.pd-retry:active:not(:disabled) {
  transform: scale(0.97);
}
.pd-retry:hover:not(:disabled) {
  background: var(--hover);
}
.pd-retry:disabled {
  opacity: 0.65;
  cursor: wait;
}
.pd-row-main {
  padding: 0;
  border: none;
  background: transparent;
  color: var(--fg);
  font: inherit;
  text-align: left;
  cursor: pointer;
}
.pd-row-main b {
  font-size: var(--fs-12);
  font-weight: var(--fw-600);
}
.pd-expired-badge {
  display: inline-flex;
  align-items: center;
  padding: var(--space-1) var(--space-6);
  border: 1px solid var(--bad);
  border-radius: var(--radius-4);
  background: var(--bad-soft);
  color: var(--bad);
  font-size: var(--fs-10);
  font-weight: 600;
}
.pd-status-tag {
  display: inline-flex;
  align-items: center;
  padding: var(--space-1) var(--space-6);
  border: 1px solid var(--line);
  border-radius: var(--radius-4);
  color: var(--muted);
  font-size: var(--fs-10);
}
.pd-row-actions {
  display: flex;
  align-items: center;
  gap: var(--space-6);
  flex-shrink: 0;
}
.pd-action-btn {
  min-block-size: 26px;
  padding: var(--space-4) var(--space-8);
  border: 1px solid var(--line);
  border-radius: var(--radius-6);
  background: var(--surface);
  color: var(--fg);
  font: inherit;
  font-size: var(--fs-11);
  cursor: pointer;
  transition: background var(--dur-15) ease, opacity var(--dur-15) ease, transform var(--dur-12) ease;
}
.pd-action-btn:active:not(:disabled) {
  transform: scale(0.97);
}
.pd-action-btn:hover:not(:disabled) {
  background: var(--hover);
}
.pd-action-btn.confirm {
  border-color: var(--bad);
  background: var(--bad-soft);
  color: var(--bad);
}
.pd-action-btn:disabled {
  opacity: 0.65;
  cursor: wait;
}
.pd-empty {
  color: var(--muted);
  font-size: var(--fs-12);
  animation: fade var(--dur-30) ease;
}
@media (prefers-reduced-motion: reduce) {
  .pd-error {
    animation: none;
  }
  .pd-subfilter:active,
  .pd-doc-link:active,
  .pd-retry:active,
  .pd-action-btn:active {
    transform: none;
  }
}
</style>
