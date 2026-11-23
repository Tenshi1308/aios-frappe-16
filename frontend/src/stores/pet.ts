import { computed, ref, watch } from 'vue';
import { defineStore } from 'pinia';
import { useChatStore } from './chat';
import { useModulesStore } from './modules';
import { useUiStore } from './ui';
import { useWindowManager } from '../composables/useWindowManager';
import assetIdle from '../assets/branding/fino-pet-idle.png';
import assetThinking from '../assets/branding/fino-pet-thinking.png';
import assetWorking from '../assets/branding/fino-pet-working.png';
import assetCelebration from '../assets/branding/fino-pet-celebration.png';
import assetAttention from '../assets/branding/fino-pet-attention.png';
import assetError from '../assets/branding/fino-pet-error.png';
import assetFallen from '../assets/branding/fino-pet-fallen.png';
import assetWalkLeft from '../assets/branding/fino-pet-walk-left.png';
import assetWalkRight from '../assets/branding/fino-pet-walk-right.png';
import assetAnnoyed from '../assets/branding/fino-pet-annoyed.png';
import assetAngry from '../assets/branding/fino-pet-angry.png';

export type PetState =
  | 'error'
  | 'fallen'
  | 'working'
  | 'done'
  | 'attention'
  | 'thinking'
  | 'idle';

export type PetPose = PetState | 'walk-left' | 'walk-right' | 'annoyed' | 'angry';

export type PetAnchorKind = 'default' | 'start' | 'window' | 'chat' | 'search';
export type PetAnchorSize = 'default' | 'docked-title' | 'docked-chat';

export interface PetAnchor {
  kind: PetAnchorKind;
  targetId: string | null;
  size: PetAnchorSize;
}

export interface PetPosition {
  x: number;
  y: number;
}

export const PET_VISIBLE_STORAGE_KEY = 'aios.desk.pet.visible';
export const PET_POSITION_STORAGE_KEY = 'aios.desk.pet.position';
export const PET_MOTION_STORAGE_KEY = 'aios.desk.pet.motion';
export const DONE_DURATION_MS = 1500;
export const ERROR_TO_FALLEN_MS = 1200;
export const POKE_DURATION_MS = 550;
export const POKE_WINDOW_MS = 3000;
export const POKE_ANGRY_DURATION_MS = 2000;
export const POKE_ANNOYED_MIN = 4;
export const POKE_ANGRY_COUNT = 7;

export const PET_ASSETS: Record<PetState, string> = {
  error: assetError,
  fallen: assetFallen,
  working: assetWorking,
  done: assetCelebration,
  attention: assetAttention,
  thinking: assetThinking,
  idle: assetIdle,
};

export const PET_POSE_ASSETS: Record<PetPose, string> = {
  ...PET_ASSETS,
  'walk-left': assetWalkLeft,
  'walk-right': assetWalkRight,
  annoyed: assetAnnoyed,
  angry: assetAngry,
};

function readVisible(): boolean {
  try {
    const raw = globalThis.localStorage?.getItem(PET_VISIBLE_STORAGE_KEY);
    if (raw === '0' || raw === 'false') return false;
    return true;
  } catch (err) {
    console.warn('[pet] Gagal membaca visibilitas dari localStorage', err);
    return true;
  }
}

function readMotionEnabled(): boolean {
  try {
    const raw = globalThis.localStorage?.getItem(PET_MOTION_STORAGE_KEY);
    if (raw === '0' || raw === 'false') return false;
    return true;
  } catch (err) {
    console.warn('[pet] Gagal membaca pengaturan gerakan dari localStorage', err);
    return true;
  }
}

function readPosition(): PetPosition | null {
  try {
    const raw = globalThis.localStorage?.getItem(PET_POSITION_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as { x?: unknown; y?: unknown };
    if (
      typeof parsed.x === 'number' &&
      Number.isFinite(parsed.x) &&
      typeof parsed.y === 'number' &&
      Number.isFinite(parsed.y)
    ) {
      return { x: parsed.x, y: parsed.y };
    }
    return null;
  } catch (err) {
    console.warn('[pet] Gagal membaca posisi dari localStorage', err);
    return null;
  }
}

function writeStorage(key: string, value: string | null): void {
  try {
    if (value === null) {
      globalThis.localStorage?.removeItem(key);
    } else {
      globalThis.localStorage?.setItem(key, value);
    }
  } catch (err) {
    console.warn(`[pet] Gagal menyimpan ${key} ke localStorage`, err);
  }
}

export const usePetStore = defineStore('pet', () => {
  const chat = useChatStore();
  const modules = useModulesStore();
  const ui = useUiStore();
  const wm = useWindowManager();

  const visible = ref<boolean>(readVisible());
  const motionEnabled = ref<boolean>(readMotionEnabled());
  const position = ref<PetPosition | null>(readPosition());
  const transient = ref<'done' | 'error' | 'fallen' | null>(null);
  const poking = ref<boolean>(false);
  const attentionDismissed = ref<boolean>(false);
  const manualOverride = ref<boolean>(false);
  const lastSurface = ref<'window' | 'agent'>('window');
  const glidingDirection = ref<'left' | 'right' | null>(null);
  const pokeCount = ref<number>(0);
  const pokeMood = ref<'annoyed' | 'angry' | null>(null);

  let transientTimer: ReturnType<typeof setTimeout> | null = null;
  let pokeTimer: ReturnType<typeof setTimeout> | null = null;
  let pokeWindowTimer: ReturnType<typeof setTimeout> | null = null;
  let angryTimer: ReturnType<typeof setTimeout> | null = null;

  function clearTransientTimer() {
    if (transientTimer !== null) {
      clearTimeout(transientTimer);
      transientTimer = null;
    }
  }

  function clearTransient() {
    clearTransientTimer();
    transient.value = null;
  }

  function triggerDone() {
    clearTransientTimer();
    transient.value = 'done';
    transientTimer = setTimeout(() => {
      transientTimer = null;
      if (transient.value === 'done') {
        transient.value = null;
      }
    }, DONE_DURATION_MS);
  }

  function triggerError() {
    clearTransientTimer();
    transient.value = 'error';
    transientTimer = setTimeout(() => {
      transientTimer = null;
      if (transient.value === 'error') {
        transient.value = 'fallen';
      }
    }, ERROR_TO_FALLEN_MS);
  }

  function rescue() {
    if (transient.value === 'fallen' || transient.value === 'error') {
      clearTransient();
    }
  }

  function triggerPokeFeedback() {
    if (pokeTimer !== null) clearTimeout(pokeTimer);
    poking.value = true;
    pokeTimer = setTimeout(() => {
      pokeTimer = null;
      poking.value = false;
    }, POKE_DURATION_MS);
  }

  function clearPokeEscalation() {
    if (pokeWindowTimer !== null) {
      clearTimeout(pokeWindowTimer);
      pokeWindowTimer = null;
    }
    if (angryTimer !== null) {
      clearTimeout(angryTimer);
      angryTimer = null;
    }
    pokeCount.value = 0;
    pokeMood.value = null;
  }

  const isWorking = computed(() =>
    Object.entries(chat.streaming).some(([branch, active]) => {
      if (!active) return false;
      const list = chat.threadFor(branch);
      const last = list[list.length - 1];
      if (!last || last.role !== 'agent' || !last.live) return false;
      return (last.steps?.length ?? 0) > 0 || last.text.length > 0;
    }),
  );

  const isThinking = computed(() => {
    const hasEarlyStream = Object.entries(chat.streaming).some(([branch, active]) => {
      if (!active) return false;
      const list = chat.threadFor(branch);
      const last = list[list.length - 1];
      if (!last || last.role !== 'agent' || !last.live) return true;
      return (last.steps?.length ?? 0) === 0 && last.text.length === 0;
    });
    if (hasEarlyStream) return true;
    if (Object.values(chat.historyLoading).some(Boolean)) return true;
    return Object.values(chat.uploadProgress).some((pct) => pct > 0);
  });

  const hasAttention = computed(
    () => chat.proactiveUnreadCount > 0 && !attentionDismissed.value,
  );

  watch(
    () => chat.proactiveUnreadCount,
    (count, prev) => {
      if (count <= 0 || count > (prev ?? 0)) {
        attentionDismissed.value = false;
      }
    },
  );

  watch(
    () => chat.lastTurn?.seq,
    () => {
      const turn = chat.lastTurn;
      if (!turn) return;
      if (turn.outcome === 'ok') {
        triggerDone();
      } else if (turn.outcome === 'error') {
        triggerError();
      } else if (turn.outcome === 'stopped') {
        if (transient.value === 'done') clearTransient();
      }
    },
  );

  // Prioritas terkunci: error/fallen > working > done > attention > thinking > idle
  const state = computed<PetState>(() => {
    if (transient.value === 'error') return 'error';
    if (transient.value === 'fallen') return 'fallen';
    if (isWorking.value) return 'working';
    if (transient.value === 'done') return 'done';
    if (hasAttention.value) return 'attention';
    if (isThinking.value) return 'thinking';
    return 'idle';
  });

  const isAgentStreaming = computed(() => Object.values(chat.streaming).some(Boolean));

  const desiredAnchor = computed<PetAnchor>(() => {
    if (ui.flyout === 'search') {
      return { kind: 'search', targetId: 'search', size: 'docked-title' };
    }
    if (ui.flyout === 'start') {
      return { kind: 'start', targetId: 'start', size: 'docked-title' };
    }
    const activeWin = wm.activeId.value
      ? wm.windows.find((w) => w.id === wm.activeId.value && !w.min) ?? null
      : null;
    if (ui.agentOpen && isAgentStreaming.value) {
      return { kind: 'chat', targetId: 'agent', size: 'docked-chat' };
    }
    if (ui.agentOpen && activeWin) {
      if (lastSurface.value === 'agent') {
        return { kind: 'chat', targetId: 'agent', size: 'docked-chat' };
      }
      return { kind: 'window', targetId: activeWin.id, size: 'docked-title' };
    }
    if (ui.agentOpen) {
      return { kind: 'chat', targetId: 'agent', size: 'docked-chat' };
    }
    if (activeWin) {
      return { kind: 'window', targetId: activeWin.id, size: 'docked-title' };
    }
    return { kind: 'default', targetId: null, size: 'default' };
  });

  const currentAnchor = ref<PetAnchor>(desiredAnchor.value);

  function releaseManualOverride() {
    if (state.value === 'error' || state.value === 'fallen') return;
    manualOverride.value = false;
  }

  watch(
    [desiredAnchor, state],
    ([nextAnchor, nextState]) => {
      if (nextState === 'error' || nextState === 'fallen') return;
      if (
        currentAnchor.value.kind !== nextAnchor.kind ||
        currentAnchor.value.targetId !== nextAnchor.targetId ||
        currentAnchor.value.size !== nextAnchor.size
      ) {
        currentAnchor.value = nextAnchor;
      }
    },
    { immediate: true },
  );

  watch(
    () => wm.focusSeq.value,
    () => {
      lastSurface.value = 'window';
      releaseManualOverride();
    },
  );

  watch(
    () => wm.windowChangeSeq.value,
    () => {
      releaseManualOverride();
    },
  );

  watch(
    () => ui.agentFocusSeq,
    () => {
      lastSurface.value = 'agent';
      releaseManualOverride();
    },
  );

  watch(
    [() => ui.flyout, () => ui.agentOpen, () => ui.agentFullscreen],
    () => {
      releaseManualOverride();
    },
  );

  watch(isAgentStreaming, (streaming) => {
    if (streaming && ui.agentOpen) {
      releaseManualOverride();
    }
  });

  const isSearchTyping = computed(
    () => ui.flyout === 'search' && (ui.searchQuery.trim().length > 0 || modules.searchLoading),
  );

  function startGlide(dir: 'left' | 'right') {
    glidingDirection.value = dir;
  }

  function stopGlide() {
    glidingDirection.value = null;
  }

  const pose = computed<PetPose>(() => {
    const s = state.value;
    if (s === 'error' || s === 'fallen' || s === 'working' || s === 'done' || s === 'attention') {
      return s;
    }
    if (pokeMood.value === 'angry') return 'angry';
    if (pokeMood.value === 'annoyed') return 'annoyed';
    if (glidingDirection.value === 'left') return 'walk-left';
    if (glidingDirection.value === 'right') return 'walk-right';
    if (s === 'idle' && currentAnchor.value.kind === 'search') {
      return isSearchTyping.value ? 'thinking' : 'idle';
    }
    return s;
  });

  watch(state, (nextState) => {
    if (nextState !== 'idle' && nextState !== 'thinking') {
      clearPokeEscalation();
    }
  });

  const assetSrc = computed<string>(() => PET_POSE_ASSETS[pose.value]);

  function dismissAttention() {
    attentionDismissed.value = true;
    void chat.clearProactiveUnread();
  }

  function poke() {
    if (state.value === 'fallen' || state.value === 'error') {
      clearPokeEscalation();
      rescue();
      triggerPokeFeedback();
      return;
    }
    if (state.value === 'attention') {
      dismissAttention();
      triggerPokeFeedback();
      return;
    }
    if (state.value !== 'idle' && state.value !== 'thinking') {
      clearPokeEscalation();
      triggerPokeFeedback();
      return;
    }
    if (pokeMood.value === 'angry') {
      return;
    }

    pokeCount.value += 1;
    triggerPokeFeedback();
    if (pokeWindowTimer !== null) {
      clearTimeout(pokeWindowTimer);
      pokeWindowTimer = null;
    }

    if (pokeCount.value >= POKE_ANGRY_COUNT) {
      pokeMood.value = 'angry';
      if (angryTimer !== null) clearTimeout(angryTimer);
      angryTimer = setTimeout(() => {
        angryTimer = null;
        pokeMood.value = null;
        pokeCount.value = 0;
      }, POKE_ANGRY_DURATION_MS);
      return;
    }

    pokeMood.value = pokeCount.value >= POKE_ANNOYED_MIN ? 'annoyed' : null;
    pokeWindowTimer = setTimeout(() => {
      pokeWindowTimer = null;
      pokeCount.value = 0;
      pokeMood.value = null;
    }, POKE_WINDOW_MS);
  }

  function setVisible(next: boolean) {
    visible.value = next;
    writeStorage(PET_VISIBLE_STORAGE_KEY, next ? '1' : '0');
  }

  function setMotionEnabled(next: boolean) {
    motionEnabled.value = next;
    writeStorage(PET_MOTION_STORAGE_KEY, next ? '1' : '0');
    if (!next) {
      stopGlide();
    }
  }

  function setPosition(pos: PetPosition | null) {
    position.value = pos ? { x: Math.round(pos.x), y: Math.round(pos.y) } : null;
    writeStorage(
      PET_POSITION_STORAGE_KEY,
      position.value ? JSON.stringify(position.value) : null,
    );
  }

  function setDragPosition(pos: PetPosition) {
    setPosition(pos);
    manualOverride.value = true;
    stopGlide();
  }

  return {
    visible,
    motionEnabled,
    position,
    poking,
    state,
    pose,
    assetSrc,
    currentAnchor,
    manualOverride,
    glidingDirection,
    isAgentStreaming,
    pokeCount,
    pokeMood,
    clearPokeEscalation,
    setVisible,
    setMotionEnabled,
    setPosition,
    setDragPosition,
    startGlide,
    stopGlide,
    poke,
    rescue,
    dismissAttention,
    triggerDone,
    triggerError,
  };
});
