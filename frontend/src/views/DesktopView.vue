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
import { setInsightsFilter } from '../composables/insightsFilter';
import { currentBrand } from '../utils/theme';
import AgentPanel from '../components/agent/AgentPanel.vue';
import AgentAvatar from '../components/base/AgentAvatar.vue';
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

/** Tautan "Lihat semua temuan" di ringkasan proaktif (Ten 22 Nov 16:22) menunjuk
 *  `/?insights=1&date=…&rule_key=…`. Query selamat dari sinkronisasi route fase di
 *  App.vue karena nama route tetap 'desktop'; window dibuka setelah sesi siap. */
function openInsightsFromQuery() {
  if (String(route.query.insights ?? '') !== '1') return;
  const date = String(route.query.date ?? '');
  const ruleKey = String(route.query.rule_key ?? '');
  if (date) setInsightsFilter(date, ruleKey);
  wm.open('insights', 'Insight Proaktif');
  void router.replace({ query: { ...route.query, insights: undefined, date: undefined, rule_key: undefined } });
}

onMounted(() => {
  setWindowBounds(bounds);
  void branches.load();
  void modules.loadBootstrap();
  pingHeartbeat();
  void chat.pollProactiveInsights();
  heartbeatTimer = window.setInterval(pingHeartbeat, 60_000);
  proactivePollTimer = window.setInterval(() => void chat.pollProactiveInsights(), 30_000);
  window.addEventListener('keydown', onKey);
  openInsightsFromQuery();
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
const salesProactiveActive = computed(() =>
  (modules.settings?.proactive_branches ?? []).some((b) => b.branch === 'sales'),
);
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
    // Ikon "Insight Proaktif" milik Sales (Ten 22 Nov 19:27): tampil hanya bila
    // Sales aktif — state yang sama dengan tab Insight Proaktif di Settings
    // (settings.proactive_branches, di-refresh lewat loadSettings setelah toggle).
    ...(salesProactiveActive.value
      ? [{
          id: 'insights',
          label: 'Insight Proaktif',
          icon: 'chart',
          neutral: true,
          run: () => {
            setInsightsFilter('', '');
            wm.open('insights', 'Insight Proaktif');
          },
        }]
      : []),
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
            :style="d.colorToken ? { background: `var(--${d.colorToken})` } : undefined"
          >
            <AgentAvatar
              v-if="isFintoBrand && d.domainKey"
              :branch-key="d.domainKey"
              :name="d.label"
              size="lg"
            />
            <AppIcon v-else :name="d.icon" :size="24" />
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
        container-class="domain-banner domain-error desk-banner"
        button-class="domain-refresh"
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
