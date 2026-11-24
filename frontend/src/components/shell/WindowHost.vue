<script setup lang="ts">
import { computed, watch } from 'vue';
import { useWindowManager } from '../../composables/useWindowManager';
import { useChatStore } from '../../stores/chat';
import { currentBrand } from '../../utils/theme';
import AppIcon from '../base/AppIcon.vue';
import EkasaMark from '../base/EkasaMark.vue';
import ApprovalCardWindow from '../windows/ApprovalCardWindow.vue';
import AboutWindow from '../windows/AboutWindow.vue';
import ArtifactWindow from '../windows/ArtifactWindow.vue';
import ChannelFlagsWindow from '../windows/ChannelFlagsWindow.vue';
import DocumentDetailWindow from '../windows/DocumentDetailWindow.vue';
import FilesWindow from '../windows/FilesWindow.vue';
import InsightsWindow from '../windows/InsightsWindow.vue';
import PendingDraftsWindow from '../windows/PendingDraftsWindow.vue';
import SettingsWindow from '../windows/SettingsWindow.vue';
import ModuleWindow from '../module/ModuleWindow.vue';
import DomainWindow from '../domain/DomainWindow.vue';

const props = defineProps<{ narrow: boolean }>();

const wm = useWindowManager();
const chat = useChatStore();
const activeId = wm.activeId;
const aboutTitle = computed(() => (currentBrand.value === 'finto' ? 'Tentang Finto OS' : 'Tentang AIOS'));

watch(aboutTitle, (nextTitle) => {
  const aboutWin = wm.windows.find((w) => w.id === 'about');
  if (aboutWin) aboutWin.title = nextTitle;
});

function artifactFileUrl(windowId: string) {
  const artifact = chat.artifactWindows[windowId.slice(9)];
  return artifact?.type === 'FILE' ? artifact.file_url : '';
}

function parseDocWindowId(windowId: string): { moduleKey: string; docName: string } {
  const sep = windowId.indexOf(':', 4);
  if (sep === -1) {
    return { moduleKey: windowId.slice(4), docName: '' };
  }
  return {
    moduleKey: windowId.slice(4, sep),
    docName: windowId.slice(sep + 1),
  };
}

function openAbout() {
  wm.open('about', aboutTitle.value);
}

defineExpose({ openAbout });
</script>

<template>
  <TransitionGroup name="t-win-close" tag="div" class="win-layer">
    <div v-for="w in wm.windows" :key="w.id" class="win-slot" :style="{ zIndex: w.z }">
      <Transition name="t-win" appear>
        <div
          v-show="!w.min"
          class="win"
          :data-win-id="w.id"
          :class="{
            active: w.id === activeId,
            max: w.max || props.narrow,
            'win-geo-anim': !wm.interacting.value,
          }"
          :style="wm.winStyle(w, props.narrow)"
          @pointerdown="wm.focus(w)"
        >
          <header class="win-title" @pointerdown="wm.startDrag($event, w, props.narrow)" @dblclick="wm.toggleMax(w)">
            <span class="tile sm"><EkasaMark :size="13" accent="var(--on-accent)" /></span>
            <span class="win-name">{{ w.title }}</span>
            <div class="win-ctrls">
              <button aria-label="Minimize" @click.stop="wm.minimize(w)"><AppIcon name="minus" :size="15" /></button>
              <button v-if="!props.narrow" :aria-label="w.max ? 'Restore' : 'Maximize'" @click.stop="wm.toggleMax(w)">
                <AppIcon :name="w.max ? 'restore' : 'square'" :size="13" />
              </button>
              <button class="close" aria-label="Close" @click.stop="wm.close(w)"><AppIcon name="x" :size="15" /></button>
            </div>
          </header>
          <div class="win-body">
            <AboutWindow v-if="w.id === 'about'" />
            <SettingsWindow v-else-if="w.id === 'settings'" />
            <PendingDraftsWindow v-else-if="w.id === 'pending-drafts'" />
            <FilesWindow v-else-if="w.id === 'files'" />
            <ChannelFlagsWindow v-else-if="w.id === 'channel-flags'" />
            <InsightsWindow v-else-if="w.id === 'insights'" />
            <ApprovalCardWindow v-else-if="w.id.startsWith('approval:')" :draft-id="w.id.slice(9)" />
            <ArtifactWindow
              v-else-if="w.id.startsWith('artifact:')"
              :artifact-key="w.id.slice(9)"
              :file-url="artifactFileUrl(w.id)"
            />
            <ModuleWindow
              v-else-if="w.id.startsWith('module:')"
              :module-key="w.id.slice(7)"
            />
            <DomainWindow
              v-else-if="w.id.startsWith('domain:')"
              :domain-key="w.id.slice(7)"
            />
            <DocumentDetailWindow
              v-else-if="w.id.startsWith('doc:')"
              :module-key="parseDocWindowId(w.id).moduleKey"
              :doc-name="parseDocWindowId(w.id).docName"
            />
          </div>
          <div class="resize" @pointerdown.stop="wm.startResize($event, w, false)" />
        </div>
      </Transition>
    </div>
  </TransitionGroup>
</template>
