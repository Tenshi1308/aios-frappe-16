<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { useBranchesStore } from '../../stores/branches';
import { useChatStore } from '../../stores/chat';
import type { FileEntry } from '../../types';
import { formatBytes } from '../../utils/format';
import AccordionTransition from '../base/AccordionTransition.vue';
import AppIcon from '../base/AppIcon.vue';

interface ConversationFolder {
  id: string;
  title: string;
  files: FileEntry[];
}

interface BranchFolder {
  key: string;
  conversations: ConversationFolder[];
}

const chat = useChatStore();
const branches = useBranchesStore();
const selectedConversationId = ref('');
const expandedBranches = ref(new Set<string>());

const branchFolders = computed<BranchFolder[]>(() => {
  const grouped = new Map<string, Map<string, ConversationFolder>>();
  for (const file of chat.myFiles) {
    const branchKey = file.branch || '';
    let conversations = grouped.get(branchKey);
    if (!conversations) {
      conversations = new Map();
      grouped.set(branchKey, conversations);
    }
    let conversation = conversations.get(file.conversation_id);
    if (!conversation) {
      conversation = {
        id: file.conversation_id,
        title: file.conversation_title || file.conversation_id,
        files: [],
      };
      conversations.set(file.conversation_id, conversation);
    }
    conversation.files.push(file);
  }
  return [...grouped].map(([key, conversations]) => ({ key, conversations: [...conversations.values()] }));
});

const selectedFiles = computed(
  () => chat.myFiles.filter((file) => file.conversation_id === selectedConversationId.value),
);
const selectedBranchKey = computed(() => selectedFiles.value[0]?.branch ?? '');
const selectedBranchName = computed(
  () => branches.byKey(selectedBranchKey.value)?.name ?? selectedBranchKey.value,
);
const selectedConversationTitle = computed(() => selectedFiles.value[0]?.conversation_title ?? '');

function toggleBranch(key: string) {
  if (expandedBranches.value.has(key)) expandedBranches.value.delete(key);
  else expandedBranches.value.add(key);
}

function selectConversation(conversation: ConversationFolder, branchKey: string) {
  selectedConversationId.value = conversation.id;
  expandedBranches.value.add(branchKey);
}

async function refreshFiles() {
  await chat.loadMyFiles();
  if (!chat.myFiles.some((file) => file.conversation_id === selectedConversationId.value)) {
    selectedConversationId.value = chat.myFiles[0]?.conversation_id ?? '';
  }
  if (selectedBranchKey.value) expandedBranches.value.add(selectedBranchKey.value);
}

function formatDate(value: string) {
  if (!value) return '';
  const date = new Date(value.replace(' ', 'T'));
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString('id-ID', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

function openFile(file: FileEntry) {
  chat.openArtifact({
    type: 'FILE',
    file_id: file.file_id,
    file_name: file.file_name,
    file_url: file.file_url,
    format: file.format,
    size: file.file_size,
    conversation_id: file.conversation_id,
  });
}

onMounted(() => {
  void branches.load();
  void refreshFiles();
});
</script>

<template>
  <div class="files-window">
    <header class="files-toolbar">
      <nav class="files-breadcrumb" aria-label="Lokasi berkas">
        <span>Files</span>
        <template v-if="selectedFiles.length">
          <span aria-hidden="true">›</span>
          <span>{{ selectedBranchName }}</span>
          <span aria-hidden="true">›</span>
          <span class="files-crumb-current">{{ selectedConversationTitle }}</span>
        </template>
      </nav>
      <button class="desk-refresh" type="button" :disabled="chat.myFilesLoading" @click="refreshFiles">
        <AppIcon name="refresh" :size="14" :class="{ spin: chat.myFilesLoading }" />
        Refresh
      </button>
    </header>

    <div class="files-layout">
      <aside class="files-sidebar" aria-label="Folder percakapan">
        <div class="files-sidebar-title">Folder</div>
        <div v-if="chat.myFilesLoading && !branchFolders.length" class="files-sidebar-note is-loading">Memuat file…</div>
        <div v-else-if="!branchFolders.length" class="files-sidebar-note">Belum ada file</div>
        <template v-for="branchFolder in branchFolders" :key="branchFolder.key">
          <button
            class="files-tree-branch"
            type="button"
            :aria-expanded="expandedBranches.has(branchFolder.key)"
            @click="toggleBranch(branchFolder.key)"
          >
            <AppIcon name="folder" :size="16" />
            <span>{{ branches.byKey(branchFolder.key)?.name ?? branchFolder.key }}</span>
          </button>
          <AccordionTransition>
            <div v-if="expandedBranches.has(branchFolder.key)" class="files-tree-conversations">
              <button
                v-for="conversation in branchFolder.conversations"
                :key="conversation.id"
                class="files-tree-conversation"
                :class="{ selected: conversation.id === selectedConversationId }"
                type="button"
                @click="selectConversation(conversation, branchFolder.key)"
              >
                <AppIcon name="folder" :size="14" />
                <span>{{ conversation.title }}</span>
              </button>
            </div>
          </AccordionTransition>
        </template>
      </aside>

      <section class="files-content" aria-label="Isi percakapan">
        <div v-if="chat.myFilesLoading && !chat.myFiles.length" class="desk-state is-loading">Memuat file…</div>
        <div v-else-if="chat.myFilesError" class="desk-error">{{ chat.myFilesError }}</div>
        <div v-else-if="!selectedFiles.length" class="desk-state">Belum ada file</div>
        <div v-else class="doc-table-wrap">
          <table class="doc-table">
            <thead>
              <tr>
                <th>Nama</th>
                <th>Format</th>
                <th class="num">Ukuran</th>
                <th>Tanggal</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="file in selectedFiles"
                :key="file.file_id || file.file_url"
                class="mod-row-clickable"
                tabindex="0"
                :aria-label="`Buka ${file.file_name}`"
                @click="openFile(file)"
                @keydown.enter.prevent="openFile(file)"
              >
                <td>
                  <span class="files-name"><AppIcon name="file" :size="15" />{{ file.file_name }}</span>
                </td>
                <td>{{ file.format.toUpperCase() }}</td>
                <td class="num">{{ formatBytes(file.file_size) }}</td>
                <td>{{ formatDate(file.creation) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped>
.files-window {
  display: flex;
  flex-direction: column;
  gap: var(--space-12);
  height: 100%;
  min-height: 280px;
  color: var(--fg);
}
.files-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-10);
  min-height: 32px;
}
.files-breadcrumb {
  display: flex;
  align-items: center;
  gap: var(--space-8);
  min-width: 0;
  color: var(--muted);
  font-size: var(--fs-12);
}
.files-breadcrumb span:first-child {
  color: var(--fg);
  font-weight: var(--fw-700);
}
.files-crumb-current {
  overflow: hidden;
  color: var(--fg);
  text-overflow: ellipsis;
  white-space: nowrap;
}
.files-tree-branch,
.files-tree-conversation {
  border: 1px solid transparent;
  color: var(--fg);
  font: inherit;
  cursor: pointer;
}
.files-layout {
  display: grid;
  grid-template-columns: minmax(150px, 220px) minmax(0, 1fr);
  flex: 1;
  min-height: 0;
  overflow: hidden;
  border: 1px solid var(--line);
  border-radius: var(--radius-8);
  background: var(--surface);
}
.files-sidebar {
  overflow: auto;
  padding: var(--space-8);
  border-right: 1px solid var(--line);
  background: var(--surface-2);
}
.files-sidebar-title {
  padding: var(--space-5) var(--space-7) var(--space-8);
  color: var(--muted);
  font-size: var(--fs-10);
  font-weight: var(--fw-700);
  text-transform: uppercase;
}
.files-sidebar-note {
  padding: var(--space-18) var(--space-12);
  color: var(--muted);
  font-size: var(--fs-12);
  animation: fade var(--dur-30) ease;
}
.files-tree-branch,
.files-tree-conversation {
  display: flex;
  align-items: center;
  width: 100%;
  gap: var(--space-7);
  padding: var(--space-7);
  border-radius: var(--radius-6);
  background: transparent;
  text-align: left;
  font-size: var(--fs-11);
  transition: background var(--dur-15) ease, border-color var(--dur-15) ease;
}
.files-tree-branch span,
.files-tree-conversation span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.files-tree-branch:hover,
.files-tree-conversation:hover {
  background: var(--hover);
}
.files-tree-conversations {
  padding-left: var(--space-12);
}
.files-tree-conversation.selected {
  border-color: var(--accent);
  background: var(--accent-soft);
}
.files-content {
  display: flex;
  flex-direction: column;
  min-width: 0;
  overflow: auto;
}
.files-name {
  display: flex;
  align-items: center;
  min-width: 0;
  gap: var(--space-7);
}
.files-name :deep(svg) {
  flex: 0 0 auto;
  color: var(--accent-strong);
}
.files-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

@media (max-width: 620px) {
  .files-layout {
    grid-template-columns: minmax(110px, 38%) minmax(0, 1fr);
  }
}
</style>
