<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import Papa from 'papaparse';
import { MAX_UPLOAD_BYTES, fetchXlsxPreview, isImageFormat } from '../../api/chat';
import { useChatStore } from '../../stores/chat';
import type { FileArtifact } from '../../types';
import { formatBytes } from '../../utils/format';
import { renderMarkdown } from '../../utils/markdown';
import AppIcon from '../base/AppIcon.vue';

const props = defineProps<{ artifactKey?: string; fileUrl: string }>();

const chat = useChatStore();
const artifact = computed<FileArtifact | null>(() => {
  const a = chat.artifactWindows[props.artifactKey || props.fileUrl];
  return a && a.type === 'FILE' ? a : null;
});

const PREVIEW_MAX_BYTES = 2 * 1024 * 1024;

const loading = ref(false);
const error = ref('');
const csvRows = ref<string[][]>([]);
const mdHtml = ref('');
const sheetRows = ref<string[][]>([]);
const sheetTruncated = ref(false);

const mode = computed<'csv' | 'md' | 'pdf' | 'xlsx' | 'image' | 'meta' | 'too-large' | 'unknown'>(() => {
  const a = artifact.value;
  if (!a) return 'unknown';
  if (isImageFormat(a.format)) {
    return a.size > MAX_UPLOAD_BYTES ? 'too-large' : 'image';
  }
  if (a.size > PREVIEW_MAX_BYTES) return 'too-large';
  if (a.format === 'csv') return 'csv';
  if (a.format === 'md') return 'md';
  if (a.format === 'pdf') return 'pdf';
  if (a.format === 'xlsx') return 'xlsx';
  return 'meta';
});

async function loadPreview() {
  const kind = mode.value;
  if (kind !== 'csv' && kind !== 'md' && kind !== 'xlsx') return;
  loading.value = true;
  error.value = '';
  sheetTruncated.value = false;
  try {
    if (kind === 'xlsx') {
      const data = await fetchXlsxPreview({
        fileId: artifact.value?.file_id,
        fileUrl: props.fileUrl,
      });
      sheetRows.value = data.rows;
      sheetTruncated.value = data.truncated;
      return;
    }
    const res = await fetch(props.fileUrl, { credentials: 'same-origin' });
    if (!res.ok) {
      error.value = 'Pratinjau tidak dapat dimuat.';
      return;
    }
    if (kind === 'csv') {
      const raw = await res.text();
      const parsed = Papa.parse<string[]>(raw, { skipEmptyLines: true });
      csvRows.value = parsed.data;
    } else {
      const raw = await res.text();
      mdHtml.value = renderMarkdown(raw);
    }
  } catch {
    error.value = 'Pratinjau tidak dapat dimuat.';
  } finally {
    loading.value = false;
  }
}

onMounted(loadPreview);
</script>

<template>
  <div class="artifact-win">
    <div v-if="artifact" class="aw-meta">
      <AppIcon name="file" :size="14" />
      <span><b>{{ artifact.file_name }}</b></span>
      <span class="aw-chip">{{ artifact.format.toUpperCase() }}</span>
      <span class="aw-size">{{ formatBytes(artifact.size) }}</span>
    </div>

    <div v-else class="desk-state">Artefak tidak ditemukan.</div>

    <template v-if="artifact">
      <div v-if="loading" class="desk-state is-loading">Memuat pratinjau…</div>
      <div v-else-if="error" class="desk-error">{{ error }}</div>
      <div v-else-if="mode === 'too-large'" class="desk-state">
        Terlalu besar untuk pratinjau — silakan unduh.
      </div>

      <div v-else-if="mode === 'csv' && csvRows.length" class="doc-table-wrap">
        <table class="doc-table">
          <thead>
            <tr><th v-for="(h, i) in csvRows[0]" :key="i">{{ h }}</th></tr>
          </thead>
          <tbody>
            <tr v-for="(row, ri) in csvRows.slice(1)" :key="ri">
              <td v-for="(cell, ci) in row" :key="ci">{{ cell }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-else-if="mode === 'md'" class="aw-md md-body" v-html="mdHtml" />
      <iframe
        v-else-if="mode === 'pdf'"
        :src="props.fileUrl"
        :title="artifact.file_name"
        class="aw-frame"
      />
      <div v-else-if="mode === 'image'" class="aw-image-wrap">
        <img :src="props.fileUrl" :alt="artifact.file_name" class="aw-image" />
      </div>
      <div v-else-if="mode === 'xlsx' && sheetRows.length" class="doc-table-wrap">
        <div v-if="sheetTruncated" class="desk-state">
          Pratinjau dibatasi 200 baris pertama — unduh berkas untuk melihat seluruh isi.
        </div>
        <table class="doc-table">
          <thead>
            <tr><th v-for="(h, i) in sheetRows[0]" :key="i">{{ h }}</th></tr>
          </thead>
          <tbody>
            <tr v-for="(row, ri) in sheetRows.slice(1)" :key="ri">
              <td v-for="(cell, ci) in row" :key="ci">{{ cell }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-else class="desk-state">Pratinjau untuk format ini belum tersedia — silakan unduh.</div>

      <a class="btn ghost aw-download" :href="props.fileUrl" :download="artifact.file_name">
        Unduh {{ artifact.file_name }}
      </a>
    </template>
  </div>
</template>

<style scoped>
.artifact-win {
  display: flex;
  flex-direction: column;
  gap: var(--space-12);
  height: 100%;
  overflow: auto;
}
.aw-meta {
  display: flex;
  align-items: center;
  gap: var(--space-8);
  padding: var(--space-7) var(--space-10);
  border: 1px solid var(--line);
  border-radius: var(--radius-6);
  background: var(--surface-2);
  color: var(--fg);
  font-size: var(--fs-12);
  animation: fade var(--dur-30) ease;
}
.aw-meta b {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.aw-chip {
  padding: var(--space-1) var(--space-7);
  border-radius: var(--radius-8);
  background: var(--accent-soft);
  color: var(--accent-strong);
  font-size: var(--fs-10);
}
.aw-size {
  color: var(--muted);
}
.aw-text {
  flex: 1;
  margin: 0;
  padding: var(--space-10);
  overflow: auto;
  border: 1px solid var(--line);
  border-radius: var(--radius-6);
  background: var(--surface-2);
  color: var(--fg);
  font-family: var(--font-mono);
  font-size: var(--fs-11);
  white-space: pre-wrap;
  word-break: break-word;
}
.aw-frame {
  flex: 1;
  width: 100%;
  min-height: 300px;
  border: 1px solid var(--line);
  border-radius: var(--radius-6);
  background: var(--surface);
  animation: rise2 var(--dur-20) ease-out;
}
.aw-image-wrap {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 260px;
  padding: var(--space-10);
  overflow: auto;
  border: 1px solid var(--line);
  border-radius: var(--radius-6);
  background: var(--surface-2);
}
.aw-image {
  max-width: 100%;
  max-height: 100%;
  object-fit: contain;
  border-radius: var(--radius-6);
}
.aw-download {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: var(--space-6);
  padding: var(--space-6) var(--space-12);
  border: 1px solid var(--line);
  border-radius: var(--radius-6);
  background: var(--surface-2);
  color: var(--fg);
  font-size: var(--fs-12);
  text-decoration: none;
  transition: background var(--dur-15) ease, transform var(--dur-12) ease;
}
.aw-download:hover {
  background: var(--hover);
}
.aw-download:active {
  transform: scale(0.97);
}
.aw-md {
  flex: 1;
  overflow: auto;
  padding: var(--space-10);
  border: 1px solid var(--line);
  border-radius: var(--radius-6);
  background: var(--surface-2);
  color: var(--fg);
  font-size: var(--fs-12);
  animation: rise2 var(--dur-20) ease-out;
}
@media (prefers-reduced-motion: reduce) {
  .aw-download:active {
    transform: none;
  }
}
</style>
