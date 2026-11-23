import { computed, ref, watch } from 'vue';
import { defineStore } from 'pinia';
import { useChatStore } from './chat';
import assetIdle from '../assets/branding/fino-pet-idle.png';
import assetThinking from '../assets/branding/fino-pet-thinking.png';
import assetWorking from '../assets/branding/fino-pet-working.png';
import assetCelebration from '../assets/branding/fino-pet-celebration.png';
import assetAttention from '../assets/branding/fino-pet-attention.png';
import assetError from '../assets/branding/fino-pet-error.png';
import assetFallen from '../assets/branding/fino-pet-fallen.png';

export type PetState =
  | 'error'
  | 'fallen'
  | 'working'
  | 'done'
  | 'attention'
  | 'thinking'
  | 'idle';

export interface PetPosition {
  x: number;
  y: number;
}

export const PET_VISIBLE_STORAGE_KEY = 'aios.desk.pet.visible';
export const PET_POSITION_STORAGE_KEY = 'aios.desk.pet.position';
export const DONE_DURATION_MS = 1500;
export const ERROR_TO_FALLEN_MS = 1200;
export const POKE_DURATION_MS = 550;

export const PET_ASSETS: Record<PetState, string> = {
  error: assetError,
  fallen: assetFallen,
  working: assetWorking,
  done: assetCelebration,
  attention: assetAttention,
  thinking: assetThinking,
  idle: assetIdle,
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

  const visible = ref<boolean>(readVisible());
  const position = ref<PetPosition | null>(readPosition());
  const transient = ref<'done' | 'error' | 'fallen' | null>(null);
  const poking = ref<boolean>(false);
  const attentionDismissed = ref<boolean>(false);

  let transientTimer: ReturnType<typeof setTimeout> | null = null;
  let pokeTimer: ReturnType<typeof setTimeout> | null = null;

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

  const assetSrc = computed<string>(() => PET_ASSETS[state.value]);

  function dismissAttention() {
    attentionDismissed.value = true;
    void chat.clearProactiveUnread();
  }

  function poke() {
    if (state.value === 'fallen' || state.value === 'error') {
      rescue();
      triggerPokeFeedback();
      return;
    }
    if (state.value === 'attention') {
      dismissAttention();
      triggerPokeFeedback();
      return;
    }
    triggerPokeFeedback();
  }

  function setVisible(next: boolean) {
    visible.value = next;
    writeStorage(PET_VISIBLE_STORAGE_KEY, next ? '1' : '0');
  }

  function setPosition(pos: PetPosition | null) {
    position.value = pos ? { x: Math.round(pos.x), y: Math.round(pos.y) } : null;
    writeStorage(
      PET_POSITION_STORAGE_KEY,
      position.value ? JSON.stringify(position.value) : null,
    );
  }

  return {
    visible,
    position,
    poking,
    state,
    assetSrc,
    setVisible,
    setPosition,
    poke,
    rescue,
    dismissAttention,
    triggerDone,
    triggerError,
  };
});
