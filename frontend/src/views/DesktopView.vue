<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { useBranchesStore } from '../stores/branches';
import { useChatStore } from '../stores/chat';
import { useModulesStore } from '../stores/modules';
import { useSessionStore } from '../stores/session';
import { useUiStore } from '../stores/ui';
import { sendDeskHeartbeat } from '../api/chat';
import { setWindowBounds, useWindowManager } from '../composables/useWindowManager';
import { currentBrand } from '../utils/theme';
import AgentPanel from '../components/agent/AgentPanel.vue';
import AppIcon from '../components/base/AppIcon.vue';
import ErrorState from '../components/base/ErrorState.vue';
import FinoPet from '../components/base/FinoPet.vue';
import Toasts from '../components/base/Toasts.vue';
import SearchFlyout from '../components/shell/SearchFlyout.vue';
import StartMenu from '../components/shell/StartMenu.vue';
import Taskbar from '../components/shell/Taskbar.vue';
import WindowHost from '../components/shell/WindowHost.vue';

const props = defineProps<{ narrow: boolean }>();

const session = useSessionStore();
const branches = useBranchesStore();
const chat = useChatStore();
const modules = useModulesStore();
const ui = useUiStore();
const wm = useWindowManager();
const route = useRoute();
const router = useRouter();

const deskEl = ref<HTMLElement | null>(null);
const windowHost = ref<InstanceType<typeof WindowHost> | null>(null);
let heartbeatTimer: number | undefined;
let proactivePollTimer: number | undefined;

function pingHeartbeat() {
  if (!document.hidden && session.csrfToken) {
    void sendDeskHeartbeat(session.csrfToken).catch(() => {});
  }
}

/** Tautan ringkasan proaktif mengarah ke `/?insights=1&date=…&rule_key=…`.
 *  Pasca penyerapan ke Sales Command Center, query ini membuka beranda bidang
 *  `sales` setelah bootstrap memastikan cabang Sales aktif. */
async function openInsightsFromQuery(
  bootstrapReady?: Promise<void>,
  proactiveReady?: Promise<void>,
) {
  if (String(route.query.insights ?? '') !== '1') return;
  await (bootstrapReady ?? modules.loadBootstrap());
  if (modules.domainByKey('sales')) {
    const openTask = modules.openDomain('sales');
    await Promise.all([openTask, proactiveReady]);
    await chat.clearProactiveUnread();
  }
  void router.replace({ query: { ...route.query, insights: undefined, date: undefined, rule_key: undefined } });
}

onMounted(() => {
  setWindowBounds(bounds);
  void branches.load();
  const bootstrapReady = modules.loadBootstrap();
  pingHeartbeat();
  const proactiveReady = chat.pollProactiveInsights();
  heartbeatTimer = window.setInterval(pingHeartbeat, 60_000);
  proactivePollTimer = window.setInterval(() => {
    if (!document.hidden) void chat.pollProactiveInsights();
  }, 30_000);
  window.addEventListener('keydown', onKey);
  void openInsightsFromQuery(bootstrapReady, proactiveReady);
});
onUnmounted(() => {
  if (heartbeatTimer !== undefined) window.clearInterval(heartbeatTimer);
  if (proactivePollTimer !== undefined) window.clearInterval(proactivePollTimer);
  window.removeEventListener('keydown', onKey);
});

function bounds() {
  const el = deskEl.value;
  return el ? { w: el.clientWidth, h: el.clientHeight } : { w: window.innerWidth, h: window.innerHeight - 52 };
}

const selectedIcon = ref<string | null>(null);
const isFintoBrand = computed(() => currentBrand.value === 'finto');
interface DeskIcon {
  id: string;
  label: string;
  icon: string;
  domainKey?: string;
  colorToken?: string;
  neutral?: boolean;
  run: () => void;
}
const desktopIcons = computed<DeskIcon[]>(() => {
  const domainIcons: DeskIcon[] = modules.domains.map((d) => ({
    id: `domain:${d.key}`,
    label: d.label,
    icon: d.icon || 'tag',
    domainKey: d.key,
    colorToken: d.color_token,
    run: () => {
      void modules.openDomain(d.key);
    },
  }));
  const staticIcons: DeskIcon[] = [
    { id: 'agents', label: 'AI Agents', icon: 'sparkle', neutral: false, run: () => ui.openAgent() },
    { id: 'files', label: 'Files', icon: 'folder', neutral: true, run: () => wm.open('files', 'Files') },
    {
      id: 'about',
      label: isFintoBrand.value ? 'Tentang Finto OS' : 'Tentang AIOS',
      icon: 'desk',
      neutral: true,
      run: () => windowHost.value?.openAbout(),
    },
  ];
  return [...domainIcons, ...staticIcons];
});
function launchIcon(d: DeskIcon) {
  d.run();
}

function isCoarseOrNarrow(): boolean {
  if (props.narrow) return true;
  if (typeof window !== 'undefined' && typeof window.matchMedia === 'function') {
    return window.matchMedia('(pointer: coarse)').matches;
  }
  return false;
}

function iconClick(d: DeskIcon) {
  if (isCoarseOrNarrow()) {
    launchIcon(d);
  } else {
    selectedIcon.value = d.id;
  }
}

function onKey(e: KeyboardEvent) {
  const k = e.key.toLowerCase();
  if ((e.ctrlKey || e.metaKey) && k === 'k') {
    e.preventDefault();
    ui.openSearch();
  } else if ((e.ctrlKey || e.metaKey) && k === 'j') {
    e.preventDefault();
    ui.toggleAgent();
  } else if (e.key === 'Escape') {
    if (ui.flyout) ui.closeFlyouts();
    else if (ui.agentOpen) ui.closeAgent();
  }
}
</script>

<template>
  <section class="desktop wall">
    <div class="desk-area" ref="deskEl" @pointerdown.self="ui.closeFlyouts()">
      <div class="desk-icons" @pointerdown.self="ui.closeFlyouts()">
        <button
          v-for="d in desktopIcons"
          :key="d.id"
          class="desk-icon"
          :class="{ sel: selectedIcon === d.id }"
          @click="iconClick(d)"
          @dblclick="launchIcon(d)"
          @keydown.enter.prevent="launchIcon(d)"
        >
          <span
            class="tile xl"
            :class="{ neutral: d.neutral }"
            :data-domain-key="d.domainKey || undefined"
            :style="
              !isFintoBrand && d.colorToken
                ? { background: `var(--${d.colorToken})` }
                : isFintoBrand && d.colorToken
                  ? { '--tile-glyph': `var(--${d.colorToken})` }
                  : undefined
            "
          >
            <AppIcon :name="d.icon" :size="24" />
          </span>
          <span>{{ d.label }}</span>
        </button>
      </div>

      <div class="desk-hint">
        <span><kbd>Ctrl K</kbd> Cari</span>
        <span><kbd>Ctrl J</kbd> AI agents</span>
        <span>Klik dua kali ikon untuk membuka</span>
      </div>

      <ErrorState
        v-if="modules.bootstrapFailed"
        :message="modules.bootstrapError"
        :loading="modules.loading"
        container-class="desk-banner desk-error"
        button-class="desk-refresh"
        show-icon
        :icon-size="13"
        @retry="modules.loadBootstrap(true)"
      />

      <WindowHost ref="windowHost" :narrow="narrow" />

      <FinoPet v-if="isFintoBrand" :narrow="narrow" />

      <Transition name="t-flyout">
        <StartMenu v-if="ui.flyout === 'start'" />
        <SearchFlyout v-else-if="ui.flyout === 'search'" />
      </Transition>

      <Transition name="t-panel-right">
        <AgentPanel v-if="ui.agentOpen" />
      </Transition>

      <Toasts />
    </div>
    <Taskbar />
  </section>
</template>
