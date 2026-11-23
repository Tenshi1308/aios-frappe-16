<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { fetchInsightLogEntries, type InsightLogEntry } from '../../api/chat';
import { insightsFilter } from '../../composables/insightsFilter';
import { useChatStore } from '../../stores/chat';
import { formatDateTime } from '../../utils/format';
import AppIcon from '../base/AppIcon.vue';
import ErrorState from '../base/ErrorState.vue';

/**
 * Window daftar Insight Log proaktif — tujuan tautan "Lihat semua temuan" di
 * ringkasan (Ten 22 Nov 16:22). Terfilter tanggal pemindaian (+ rule_key opsional)
 * dan penerima = sesi yang login; saat cabang Sales mati, server mengembalikan
 * daftar kosong (gerbang D7).
 */
const chat = useChatStore();
const entries = ref<InsightLogEntry[]>([]);
const loading = ref(false);
const error = ref('');

const filterLabel = computed(() => {
  const parts: string[] = [];
  if (insightsFilter.date) parts.push(insightsFilter.date);
  if (insightsFilter.ruleKey) parts.push(insightsFilter.ruleKey);
  return parts.join(' · ');
});

const RULE_LABELS: Record<string, string> = {
  quotation_followup: 'Follow-up Penawaran',
  so_fulfillment: 'Monitor Pengiriman SO',
  delivered_unbilled: 'Surat Jalan Belum Ditagih',
  churn_reactivation: 'Churn & Reaktivasi',
  purchase_pattern_reorder: 'Pola Pembelian',
  pricing_discount_anomaly: 'Anomali Harga',
  intelligent_drafting: 'Usulan Draf',
  transaction_anomaly: 'Anomali Transaksi',
};

function ruleLabel(key: string): string {
  return RULE_LABELS[key] ?? key;
}

async function load() {
  loading.value = true;
  error.value = '';
  try {
    const res = await fetchInsightLogEntries(insightsFilter.date, insightsFilter.ruleKey || undefined);
    entries.value = res.entries;
  } catch {
    // Pesan generik, detail teknis tetap tercatat di Error Log server.
    error.value = 'Daftar insight gagal dimuat. Coba lagi atau periksa Error Log.';
  } finally {
    loading.value = false;
  }
}

onMounted(() => {
  void chat.clearProactiveUnread();
  void load();
});
</script>

<template>
  <div class="il">
    <div class="il-head">
      <p class="il-filter">Temuan {{ filterLabel || 'semua' }} · milik sesi Anda</p>
      <button class="il-btn" aria-label="Muat ulang" :disabled="loading" @click="load()">
        <AppIcon name="refresh" :size="13" />
        Muat ulang
      </button>
    </div>

    <ErrorState
      v-if="error"
      :message="error"
      container-class="il-error"
      button-class="il-btn"
      show-icon
      @retry="load()"
    />
    <div v-else-if="loading && !entries.length" class="il-empty is-loading">Memuat temuan…</div>
    <div v-else-if="!entries.length" class="il-empty">
      Tidak ada temuan tercatat untuk filter ini. Saat cabang Sales tidak aktif, daftar juga kosong.
    </div>
    <ul v-else class="il-list">
      <li v-for="row in entries" :key="row.name" class="il-item" :data-status="row.status">
        <div class="il-row">
          <span class="il-rule">{{ ruleLabel(row.rule_key) }}</span>
          <span class="il-meta">{{ formatDateTime(row.creation) }}</span>
        </div>
        <p class="il-ref">{{ row.reference_doctype }} · {{ row.reference_name }}</p>
        <p class="il-meta">Kanal: {{ row.channel || '-' }} · Status: {{ row.status }}</p>
        <p v-if="row.reason" class="il-reason">{{ row.reason }}</p>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.il {
  display: flex;
  flex-direction: column;
  gap: 10px;
  height: 100%;
  overflow: hidden;
}
.il-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}
.il-filter {
  margin: 0;
  font-size: var(--fs-12);
  color: var(--muted);
}
.il-btn {
  border: 1px solid var(--line);
  background: transparent;
  color: var(--fg);
  border-radius: var(--radius-6);
  padding: 5px 10px;
  font-size: var(--fs-12);
  cursor: pointer;
}
.il-btn:disabled {
  opacity: 0.6;
  cursor: default;
}
.il-list {
  list-style: none;
  margin: 0;
  padding: 0;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: var(--space-8);
}
.il-item {
  border: 1px solid var(--line);
  border-radius: var(--radius-10);
  padding: var(--space-8) var(--space-10);
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
}
.il-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-8);
}
.il-rule {
  font-size: var(--fs-12);
  font-weight: 600;
  color: var(--fg);
}
.il-ref,
.il-meta,
.il-reason {
  margin: 0;
  font-size: var(--fs-12);
  color: var(--muted);
  overflow-wrap: anywhere;
}
.il-reason {
  font-style: italic;
}
.il-empty {
  border: 1px dashed var(--line);
  border-radius: var(--radius-10);
  padding: var(--space-16) var(--space-12);
  text-align: center;
  font-size: var(--fs-12);
  color: var(--muted);
}
.il-empty.is-loading {
  opacity: 0.7;
}
</style>
