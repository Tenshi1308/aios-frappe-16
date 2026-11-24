<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch, type CSSProperties } from 'vue';
import { useBranchesStore } from '../../stores/branches';
import { useChatStore } from '../../stores/chat';
import { usePetStore, type PetAnchor, type PetPosition } from '../../stores/pet';
import { useUiStore } from '../../stores/ui';
import { useWindowManager } from '../../composables/useWindowManager';

const props = defineProps<{ narrow?: boolean }>();

const branches = useBranchesStore();
const chat = useChatStore();
const pet = usePetStore();
const ui = useUiStore();
const wm = useWindowManager();

const layerEl = ref<HTMLElement | null>(null);
const bodyEl = ref<HTMLElement | null>(null);
const isDragging = ref(false);
const isGliding = ref(false);
const dragPos = ref<PetPosition | null>(null);
const renderedPos = ref<PetPosition>({ x: 0, y: 0 });
const renderedScale = ref(1);
const hasInitializedLayout = ref(false);
const lookOffset = ref<PetPosition>({ x: 0, y: 0 });
const reducedMotion = ref(false);
const allowMotion = computed(() => pet.motionEnabled && !reducedMotion.value);

const DRAG_THRESHOLD = 5;

const STATE_LABELS: Record<string, string> = {
  idle: 'Fino sedang siaga — klik untuk menyapa atau seret untuk memindahkan',
  thinking: 'Fino sedang berpikir — seret untuk memindahkan',
  working: 'Fino sedang bekerja menganalisis — seret untuk memindahkan',
  done: 'Fino merayakan tugas selesai',
  attention: 'Fino punya temuan proaktif baru — klik untuk melihat atau menyapa',
  error: 'Fino mengalami gangguan — klik untuk menolong',
  fallen: 'Fino terjatuh — klik untuk menolong berdiri',
};

const ariaLabel = computed(() => {
  if (pet.pose === 'annoyed') return 'Fino mulai kesal karena terlalu sering disentuh';
  if (pet.pose === 'angry') return 'Fino marah sebentar karena terus disentuh';
  return STATE_LABELS[pet.state] ?? 'Pet Fino';
});

interface DragSession {
  pointerId: number;
  startX: number;
  startY: number;
  originLeft: number;
  originTop: number;
  moved: boolean;
}

interface PetMetrics {
  baseSize: number;
  dockedTitleSize: number;
  dockedChatSize: number;
  edgeRight: number;
  edgeBottom: number;
  panelEdge: number;
  gap: number;
  moveDurMs: number;
}

let dragSession: DragSession | null = null;
let resizeObserver: ResizeObserver | null = null;
let flyoutObserver: ResizeObserver | null = null;
let motionQuery: MediaQueryList | null = null;
let lookRaf: number | null = null;
let glideEndTimer: number | null = null;
let pendingPointer: { clientX: number; clientY: number } | null = null;

function parseCssPx(cs: CSSStyleDeclaration, prop: string): number {
  const val = parseFloat(cs.getPropertyValue(prop));
  return Number.isFinite(val) ? val : 0;
}

function parseCssMs(cs: CSSStyleDeclaration, prop: string): number {
  const raw = cs.getPropertyValue(prop).trim();
  const num = parseFloat(raw);
  if (!Number.isFinite(num) || num <= 0) return 0;
  return raw.endsWith('ms') ? num : num * 1000;
}

function readMetrics(): PetMetrics {
  const layer = layerEl.value;
  if (!layer) {
    return { baseSize: 0, dockedTitleSize: 0, dockedChatSize: 0, edgeRight: 0, edgeBottom: 0, panelEdge: 0, gap: 0, moveDurMs: 0 };
  }
  const cs = window.getComputedStyle(layer);
  const fullSize = parseCssPx(cs, '--pet-size');
  const narrowSize = parseCssPx(cs, '--pet-size-narrow');
  const baseSize = props.narrow ? narrowSize : fullSize;
  return {
    baseSize,
    dockedTitleSize: parseCssPx(cs, '--pet-size-docked-title') || baseSize,
    dockedChatSize: parseCssPx(cs, '--pet-size-docked-chat') || baseSize,
    edgeRight: parseCssPx(cs, '--space-18'),
    edgeBottom: parseCssPx(cs, '--space-14'),
    panelEdge: parseCssPx(cs, '--space-10'),
    gap: parseCssPx(cs, '--space-8'),
    moveDurMs: parseCssMs(cs, '--pet-move-dur'),
  };
}

function effectiveSize(scale: number, metrics: PetMetrics): { w: number; h: number } {
  const baseW = bodyEl.value?.offsetWidth || metrics.baseSize;
  const baseH = bodyEl.value?.offsetHeight || metrics.baseSize;
  return {
    w: Math.round(baseW * scale),
    h: Math.round(baseH * scale),
  };
}

function clampPosition(pos: PetPosition, scale = renderedScale.value): PetPosition {
  const layer = layerEl.value;
  const body = bodyEl.value;
  if (!layer || !body) return pos;
  const metrics = readMetrics();
  const { w, h } = effectiveSize(scale, metrics);
  const maxX = Math.max(0, layer.clientWidth - w);
  const maxY = Math.max(0, layer.clientHeight - h);
  return {
    x: Math.min(Math.max(0, Math.round(pos.x)), maxX),
    y: Math.min(Math.max(0, Math.round(pos.y)), maxY),
  };
}

function defaultCornerPosition(scale: number, metrics: PetMetrics): PetPosition {
  const layer = layerEl.value;
  if (!layer) return { x: 0, y: 0 };
  const { w, h } = effectiveSize(scale, metrics);
  return {
    x: Math.max(0, layer.clientWidth - w - metrics.edgeRight),
    y: Math.max(0, layer.clientHeight - h - metrics.edgeBottom),
  };
}

function scaleForAnchor(anchor: PetAnchor, metrics: PetMetrics): number {
  if (!metrics.baseSize) return 1;
  if (anchor.size === 'docked-title') {
    return Math.min(1, metrics.dockedTitleSize / metrics.baseSize);
  }
  if (anchor.size === 'docked-chat') {
    return Math.min(1, metrics.dockedChatSize / metrics.baseSize);
  }
  return 1;
}

function resolveWindowAnchor(winId: string, scale: number, metrics: PetMetrics): PetPosition | null {
  const layer = layerEl.value;
  const desk = layer?.parentElement;
  if (!layer || !desk) return null;
  const win = wm.windows.find((w) => w.id === winId && !w.min);
  if (!win) return null;

  const isFullscreenWin = win.max || !!props.narrow;
  const winLeft = isFullscreenWin ? 0 : win.x;
  const winTop = isFullscreenWin ? 0 : win.y;
  const winWidth = isFullscreenWin ? layer.clientWidth : win.w;
  const winRight = winLeft + winWidth;

  const winEl = Array.from(desk.querySelectorAll<HTMLElement>('.win[data-win-id]')).find(
    (el) => el.dataset.winId === winId,
  );
  const titleEl = winEl?.querySelector<HTMLElement>('.win-title');
  const ctrlsEl = winEl?.querySelector<HTMLElement>('.win-ctrls');
  const nameEl = winEl?.querySelector<HTMLElement>('.win-name');
  const titleH = titleEl?.offsetHeight || 0;
  const ctrlsW = ctrlsEl?.offsetWidth || 0;
  const { w: effW, h: effH } = effectiveSize(scale, metrics);
  const centeredY = Math.max(0, winTop - Math.round((effH - titleH) / 2));

  if (!isFullscreenWin && winLeft >= effW + metrics.gap) {
    return {
      x: Math.min(winLeft - effW - metrics.gap, Math.max(0, layer.clientWidth - effW)),
      y: centeredY,
    };
  }

  const maxViewportX = Math.max(0, layer.clientWidth - effW - metrics.gap);
  const beforeCtrlsX = Math.min(winRight - ctrlsW - effW - metrics.gap, maxViewportX);
  let safeMinX = Math.max(0, winLeft + metrics.gap);
  if (nameEl) {
    let textW = 0;
    if (nameEl.firstChild && typeof document.createRange === 'function') {
      const range = document.createRange();
      range.selectNodeContents(nameEl);
      textW = Math.min(nameEl.offsetWidth, Math.ceil(range.getBoundingClientRect().width));
    }
    safeMinX = Math.max(safeMinX, winLeft + nameEl.offsetLeft + textW + metrics.gap);
  }

  if (beforeCtrlsX >= safeMinX) {
    return {
      x: beforeCtrlsX,
      y: centeredY,
    };
  }

  if (!isFullscreenWin && winRight + metrics.gap + effW <= layer.clientWidth) {
    return {
      x: winRight + metrics.gap,
      y: centeredY,
    };
  }

  return {
    x: Math.max(0, Math.min(winRight - effW - metrics.gap, maxViewportX)),
    y: Math.max(0, winTop + titleH + metrics.gap),
  };
}

function resolveChatAnchor(scale: number, metrics: PetMetrics): PetPosition | null {
  const layer = layerEl.value;
  const desk = layer?.parentElement;
  if (!layer || !desk) return null;
  const panelEl = desk.querySelector<HTMLElement>('.agent-panel');
  if (!panelEl) return null;

  const { w: effW, h: effH } = effectiveSize(scale, metrics);
  const isFull = ui.agentFullscreen || !!props.narrow;
  const edgePad = metrics.panelEdge;
  const panelWidth = isFull
    ? layer.clientWidth
    : Math.min(ui.agentWidth, Math.max(0, layer.clientWidth - edgePad * 2));
  const panelLeft = isFull ? 0 : Math.max(0, layer.clientWidth - edgePad - panelWidth);

  const layerRect = layer.getBoundingClientRect();
  const threadEl = panelEl.querySelector<HTMLElement>('.ap-thread');
  const threadRect = threadEl?.getBoundingClientRect();
  const threadTop = threadRect ? Math.max(0, threadRect.top - layerRect.top) : metrics.gap;
  const threadBottom = threadRect
    ? Math.min(layer.clientHeight, threadRect.bottom - layerRect.top)
    : layer.clientHeight;

  const bubbles = threadEl?.querySelectorAll<HTMLElement>('.msg.agent .bubble');
  const lastBubble = bubbles && bubbles.length ? bubbles[bubbles.length - 1] : null;
  let y = Math.max(threadTop, threadBottom - effH - metrics.gap);
  if (lastBubble) {
    const bTop = lastBubble.getBoundingClientRect().top - layerRect.top;
    const maxThreadY = Math.max(threadTop, threadBottom - effH);
    y = Math.min(Math.max(bTop, threadTop), maxThreadY);
  }

  if (!isFull && panelLeft >= effW + metrics.gap * 2) {
    return {
      x: panelLeft - effW - metrics.gap,
      y,
    };
  }
  return {
    x: panelLeft + panelWidth - effW - metrics.edgeBottom,
    y,
  };
}

function resolveStartAnchor(scale: number, metrics: PetMetrics): PetPosition | null {
  const layer = layerEl.value;
  const desk = layer?.parentElement;
  if (!layer || !desk) return null;
  const startEl = desk.querySelector<HTMLElement>('.flyout[data-flyout="start"]');
  if (!startEl) return null;

  const { w: effW, h: effH } = effectiveSize(scale, metrics);
  const flRight = startEl.offsetLeft + startEl.offsetWidth / 2;
  const flTop = startEl.offsetTop;

  if (flRight + metrics.gap + effW <= layer.clientWidth) {
    return {
      x: flRight + metrics.gap,
      y: flTop,
    };
  }
  return {
    x: flRight - effW - metrics.gap,
    y: Math.max(0, flTop - effH + metrics.gap),
  };
}

function resolveSearchAnchor(scale: number, metrics: PetMetrics): PetPosition | null {
  const layer = layerEl.value;
  const desk = layer?.parentElement;
  if (!layer || !desk) return null;
  const searchEl = desk.querySelector<HTMLElement>('.flyout[data-flyout="search"]');
  if (!searchEl) return null;

  const { w: effW, h: effH } = effectiveSize(scale, metrics);
  const flLeft = searchEl.offsetLeft - searchEl.offsetWidth / 2;
  const flTop = searchEl.offsetTop;

  if (flLeft >= effW + metrics.gap) {
    return {
      x: flLeft - effW - metrics.gap,
      y: flTop,
    };
  }
  return {
    x: Math.max(0, flLeft),
    y: Math.max(0, flTop - effH - metrics.gap),
  };
}

function computeAnchorTarget(anchor: PetAnchor): { pos: PetPosition; scale: number } {
  const metrics = readMetrics();
  const scale = scaleForAnchor(anchor, metrics);
  let pos: PetPosition | null = null;
  if (anchor.kind === 'window' && anchor.targetId) {
    pos = resolveWindowAnchor(anchor.targetId, scale, metrics);
  } else if (anchor.kind === 'chat') {
    pos = resolveChatAnchor(scale, metrics);
  } else if (anchor.kind === 'start') {
    pos = resolveStartAnchor(scale, metrics);
  } else if (anchor.kind === 'search') {
    pos = resolveSearchAnchor(scale, metrics);
  }
  if (!pos) {
    pos = defaultCornerPosition(scale, metrics);
  }
  return { pos: clampPosition(pos, scale), scale };
}

function clearGlideTimer() {
  if (glideEndTimer !== null) {
    window.clearTimeout(glideEndTimer);
    glideEndTimer = null;
  }
}

function endGlide() {
  clearGlideTimer();
  isGliding.value = false;
  pet.stopGlide();
}

function onBodyTransitionEnd(event: TransitionEvent) {
  if (event.target === bodyEl.value && event.propertyName === 'transform') {
    endGlide();
  }
}

function syncAnchorLayout(opts: { animate: boolean }) {
  const layer = layerEl.value;
  const body = bodyEl.value;
  if (!layer || !body || isDragging.value) return;

  if (pet.manualOverride) {
    const base = pet.position ?? renderedPos.value;
    renderedPos.value = clampPosition(base, renderedScale.value);
    endGlide();
    return;
  }

  const target = computeAnchorTarget(pet.currentAnchor);
  const metrics = readMetrics();
  const dx = target.pos.x - renderedPos.value.x;
  const dy = target.pos.y - renderedPos.value.y;
  const ds = Math.abs(target.scale - renderedScale.value);
  const shouldAnimate =
    opts.animate &&
    hasInitializedLayout.value &&
    allowMotion.value &&
    !wm.interacting.value &&
    metrics.moveDurMs > 0 &&
    (Math.hypot(dx, dy) > 2 || ds > 0.01);

  if (shouldAnimate) {
    clearGlideTimer();
    isGliding.value = true;
    pet.startGlide(dx < 0 ? 'left' : 'right');
    renderedPos.value = target.pos;
    renderedScale.value = target.scale;
    glideEndTimer = window.setTimeout(endGlide, Math.round(metrics.moveDurMs * 1.15));
  } else {
    if (opts.animate || !allowMotion.value || wm.interacting.value) {
      endGlide();
    }
    renderedPos.value = target.pos;
    renderedScale.value = target.scale;
  }
  hasInitializedLayout.value = true;
}

function reclampLayout() {
  if (!hasInitializedLayout.value) return;
  syncAnchorLayout({ animate: false });
}

const activePos = computed<PetPosition>(() =>
  dragPos.value ? clampPosition(dragPos.value, renderedScale.value) : clampPosition(renderedPos.value, renderedScale.value),
);

const bodyStyle = computed<CSSProperties>(() => {
  const pos = activePos.value;
  const scale = renderedScale.value;
  return {
    left: '0',
    top: '0',
    right: 'auto',
    bottom: 'auto',
    transform: `translate3d(${pos.x}px, ${pos.y}px, 0) scale(${scale.toFixed(4)})`,
  };
});

const lookStyle = computed<CSSProperties>(() => {
  if (!allowMotion.value || isDragging.value || pet.state === 'fallen' || pet.state === 'error') {
    return {};
  }
  const { x, y } = lookOffset.value;
  const tilt = x * 0.45;
  return {
    transform: `translate3d(${x.toFixed(2)}%, ${y.toFixed(2)}%, 0) rotate(${tilt.toFixed(2)}deg)`,
  };
});

function releaseCapture(el: HTMLElement | null, pointerId: number) {
  if (!el) return;
  try {
    if (el.hasPointerCapture?.(pointerId)) {
      el.releasePointerCapture(pointerId);
    }
  } catch (err) {
    console.warn('[FinoPet] Gagal melepas pointer capture', err);
  }
}

function onPointerDown(event: PointerEvent) {
  if (event.pointerType === 'mouse' && event.button !== 0) return;
  const layer = layerEl.value;
  const body = bodyEl.value;
  if (!layer || !body) return;

  endGlide();
  const originLeft = activePos.value.x;
  const originTop = activePos.value.y;

  dragSession = {
    pointerId: event.pointerId,
    startX: event.clientX,
    startY: event.clientY,
    originLeft,
    originTop,
    moved: false,
  };

  try {
    body.setPointerCapture?.(event.pointerId);
  } catch (err) {
    console.warn('[FinoPet] Pointer capture tidak didukung untuk event ini', err);
  }
}

function onPointerMove(event: PointerEvent) {
  if (!dragSession || dragSession.pointerId !== event.pointerId) return;
  const dx = event.clientX - dragSession.startX;
  const dy = event.clientY - dragSession.startY;
  if (!dragSession.moved && Math.hypot(dx, dy) > DRAG_THRESHOLD) {
    dragSession.moved = true;
    isDragging.value = true;
  }
  if (!dragSession.moved) return;
  dragPos.value = clampPosition(
    {
      x: dragSession.originLeft + dx,
      y: dragSession.originTop + dy,
    },
    renderedScale.value,
  );
}

function finishDrag(event: PointerEvent, cancelled: boolean) {
  if (!dragSession || dragSession.pointerId !== event.pointerId) return;
  const session = dragSession;
  dragSession = null;
  releaseCapture(bodyEl.value, event.pointerId);

  const finalPos = dragPos.value;
  dragPos.value = null;
  isDragging.value = false;

  if (cancelled) return;
  if (session.moved && finalPos) {
    const clamped = clampPosition(finalPos, renderedScale.value);
    renderedPos.value = clamped;
    pet.setDragPosition(clamped);
  } else {
    pet.poke();
  }
}

function onPointerUp(event: PointerEvent) {
  finishDrag(event, false);
}

function onPointerCancel(event: PointerEvent) {
  finishDrag(event, true);
}

function onKeyPoke(event: KeyboardEvent) {
  if (event.repeat) return;
  pet.poke();
}

function scheduleLookUpdate(event: PointerEvent) {
  if (!allowMotion.value || isDragging.value) return;
  pendingPointer = { clientX: event.clientX, clientY: event.clientY };
  if (lookRaf !== null) return;
  lookRaf = window.requestAnimationFrame(() => {
    lookRaf = null;
    const pointer = pendingPointer;
    const body = bodyEl.value;
    if (!pointer || !body) return;
    const rect = body.getBoundingClientRect();
    const cx = rect.left + rect.width / 2;
    const cy = rect.top + rect.height / 2;
    const maxDist = Math.max(window.innerWidth, window.innerHeight, 1);
    const nx = Math.max(-1, Math.min(1, (pointer.clientX - cx) / (maxDist * 0.35)));
    const ny = Math.max(-1, Math.min(1, (pointer.clientY - cy) / (maxDist * 0.35)));
    lookOffset.value = { x: nx * 3, y: ny * 2 };
  });
}

function updateMotionPreference() {
  reducedMotion.value = !!motionQuery?.matches;
}

watch(allowMotion, (enabled) => {
  if (!enabled) {
    lookOffset.value = { x: 0, y: 0 };
    endGlide();
  }
});

watch(
  () => [pet.currentAnchor.kind, pet.currentAnchor.targetId, pet.currentAnchor.size, pet.manualOverride] as const,
  () => {
    if (!hasInitializedLayout.value) return;
    void nextTick(() => syncAnchorLayout({ animate: true }));
  },
);

const activeWindowRef = computed(() =>
  pet.currentAnchor.kind === 'window' && pet.currentAnchor.targetId
    ? wm.windows.find((w) => w.id === pet.currentAnchor.targetId && !w.min) ?? null
    : null,
);

watch(
  () =>
    activeWindowRef.value
      ? ([
          activeWindowRef.value.id,
          activeWindowRef.value.x,
          activeWindowRef.value.y,
          activeWindowRef.value.w,
          activeWindowRef.value.h,
          activeWindowRef.value.max,
        ] as const)
      : null,
  (next, prev) => {
    if (!next || !prev || next[0] !== prev[0] || !hasInitializedLayout.value) return;
    const maxChanged = next[5] !== prev[5];
    syncAnchorLayout({ animate: maxChanged && !wm.interacting.value });
  },
);

watch(
  () => [ui.agentWidth, ui.agentFullscreen] as const,
  (next, prev) => {
    if (!hasInitializedLayout.value || pet.currentAnchor.kind !== 'chat') return;
    const fullscreenChanged = prev !== undefined && next[1] !== prev[1];
    void nextTick(() => syncAnchorLayout({ animate: fullscreenChanged }));
  },
);

const activeThreadMessages = computed(() => {
  const key = branches.selectedKey;
  return key ? chat.threadFor(key) : [];
});

watch(
  () => {
    const msgs = activeThreadMessages.value;
    const last = msgs[msgs.length - 1];
    return [msgs.length, last?.text.length ?? 0] as const;
  },
  () => {
    if (!hasInitializedLayout.value || pet.currentAnchor.kind !== 'chat') return;
    void nextTick(() => syncAnchorLayout({ animate: false }));
  },
);

function observeActiveFlyout() {
  flyoutObserver?.disconnect();
  flyoutObserver = null;
  const desk = layerEl.value?.parentElement;
  if (!desk || typeof ResizeObserver === 'undefined' || !ui.flyout) return;
  const selector = ui.flyout === 'start' ? '.flyout[data-flyout="start"]' : '.flyout[data-flyout="search"]';
  const flyoutEl = desk.querySelector<HTMLElement>(selector);
  if (!flyoutEl) return;
  let lastW = flyoutEl.offsetWidth;
  let lastH = flyoutEl.offsetHeight;
  flyoutObserver = new ResizeObserver(() => {
    const nextW = flyoutEl.offsetWidth;
    const nextH = flyoutEl.offsetHeight;
    if (nextW === lastW && nextH === lastH) return;
    lastW = nextW;
    lastH = nextH;
    if (pet.currentAnchor.kind === 'start' || pet.currentAnchor.kind === 'search') {
      syncAnchorLayout({ animate: false });
    }
  });
  flyoutObserver.observe(flyoutEl);
}

watch(
  () => ui.flyout,
  () => {
    void nextTick(() => observeActiveFlyout());
  },
);

watch(
  () => props.narrow,
  () => {
    window.requestAnimationFrame(() => reclampLayout());
  },
);

onMounted(() => {
  motionQuery = window.matchMedia('(prefers-reduced-motion: reduce)');
  updateMotionPreference();
  motionQuery.addEventListener?.('change', updateMotionPreference);

  window.addEventListener('pointermove', scheduleLookUpdate, { passive: true });
  window.addEventListener('resize', reclampLayout, { passive: true });

  if (typeof ResizeObserver !== 'undefined' && layerEl.value) {
    resizeObserver = new ResizeObserver(() => reclampLayout());
    resizeObserver.observe(layerEl.value);
  }
  syncAnchorLayout({ animate: false });
});

onUnmounted(() => {
  clearGlideTimer();
  motionQuery?.removeEventListener?.('change', updateMotionPreference);
  window.removeEventListener('pointermove', scheduleLookUpdate);
  window.removeEventListener('resize', reclampLayout);
  if (lookRaf !== null) {
    window.cancelAnimationFrame(lookRaf);
    lookRaf = null;
  }
  resizeObserver?.disconnect();
  resizeObserver = null;
  flyoutObserver?.disconnect();
  flyoutObserver = null;
});
</script>

<template>
  <div v-if="pet.visible" ref="layerEl" class="fino-pet-layer">
    <div
      ref="bodyEl"
      class="fino-pet-body"
      :class="[
        `is-${pet.state}`,
        `anchor-${pet.currentAnchor.size}`,
        {
          'is-narrow': narrow,
          'is-dragging': isDragging,
          'is-gliding': isGliding,
          'is-motion-off': !pet.motionEnabled,
          'is-walking': pet.pose === 'walk-left' || pet.pose === 'walk-right',
          'is-poking': pet.poking,
        },
      ]"
      :style="bodyStyle"
      role="button"
      tabindex="0"
      :aria-label="ariaLabel"
      :title="ariaLabel"
      :data-pet-state="pet.state"
      :data-pet-pose="pet.pose"
      :data-pet-anchor="pet.currentAnchor.kind"
      @pointerdown="onPointerDown"
      @pointermove="onPointerMove"
      @pointerup="onPointerUp"
      @pointercancel="onPointerCancel"
      @transitionend="onBodyTransitionEnd"
      @keydown.enter.prevent="onKeyPoke"
      @keydown.space.prevent="onKeyPoke"
    >
      <div class="fino-pet-breath">
        <div class="fino-pet-look" :style="lookStyle">
          <img
            class="fino-pet-img"
            :src="pet.assetSrc"
            :alt="ariaLabel"
            draggable="false"
          />
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.fino-pet-layer {
  position: absolute;
  inset: 0;
  z-index: var(--pet-z);
  pointer-events: none;
  overflow: hidden;
}

.fino-pet-body {
  position: absolute;
  left: 0;
  top: 0;
  width: var(--pet-size);
  height: var(--pet-size);
  pointer-events: auto;
  touch-action: none;
  user-select: none;
  cursor: grab;
  border-radius: var(--radius-12);
  transform-origin: top left;
  transform: translate3d(0, 0, 0) scale(1);
}

.fino-pet-body.is-narrow {
  width: var(--pet-size-narrow);
  height: var(--pet-size-narrow);
}

.fino-pet-body.anchor-docked-title {
  --pet-target-size: var(--pet-size-docked-title);
}

.fino-pet-body.anchor-docked-chat {
  --pet-target-size: var(--pet-size-docked-chat);
}

.fino-pet-body.is-gliding {
  transition: transform var(--pet-move-dur) ease-in-out;
}

.fino-pet-body.is-motion-off {
  transition: none;
}

.fino-pet-body.is-dragging {
  cursor: grabbing;
  transition: none;
}

.fino-pet-body:focus-visible {
  outline: var(--space-2) solid var(--accent);
  outline-offset: var(--space-4);
}

.fino-pet-breath,
.fino-pet-look {
  width: 100%;
  height: 100%;
  will-change: transform;
}

.fino-pet-img {
  width: 100%;
  height: 100%;
  object-fit: contain;
  display: block;
  pointer-events: none;
}

.fino-pet-body.is-idle .fino-pet-breath,
.fino-pet-body.is-thinking .fino-pet-breath,
.fino-pet-body.is-working .fino-pet-breath {
  animation: fino-breath var(--pet-idle-dur) ease-in-out infinite;
}

.fino-pet-body.is-attention .fino-pet-breath {
  animation: fino-attention calc(var(--pet-idle-dur) * 0.7) ease-in-out infinite;
}

.fino-pet-body.is-done .fino-pet-breath {
  animation: fino-celebrate var(--dur-45) cubic-bezier(0.22, 1, 0.36, 1) 2 alternate;
}

.fino-pet-body.is-error .fino-pet-breath {
  animation: fino-error var(--dur-40) ease-out forwards;
}

.fino-pet-body.is-poking .fino-pet-breath {
  animation: fino-poke var(--dur-30) cubic-bezier(0.22, 1, 0.36, 1);
}

@keyframes fino-breath {
  0%,
  100% {
    transform: translateY(0) scale(1);
  }
  50% {
    transform: translateY(-2.5%) scale(1.018);
  }
}

@keyframes fino-attention {
  0%,
  100% {
    transform: translateY(0) rotate(0deg);
  }
  30% {
    transform: translateY(-4%) rotate(-2deg);
  }
  65% {
    transform: translateY(-2%) rotate(2deg);
  }
}

@keyframes fino-celebrate {
  0% {
    transform: translateY(0) scale(1);
  }
  100% {
    transform: translateY(-6%) scale(1.04);
  }
}

@keyframes fino-error {
  0% {
    transform: translateY(0) rotate(0deg);
  }
  50% {
    transform: translateY(4%) rotate(-4deg);
  }
  100% {
    transform: translateY(2%) rotate(0deg);
  }
}

@keyframes fino-poke {
  0% {
    transform: scale(1);
  }
  40% {
    transform: translateY(-6%) scale(1.06, 0.95);
  }
  100% {
    transform: translateY(0) scale(1);
  }
}

@media (prefers-reduced-motion: reduce) {
  .fino-pet-body {
    transition: none;
  }
  .fino-pet-body .fino-pet-breath,
  .fino-pet-body .fino-pet-look {
    animation: none;
    transition: none;
    transform: none;
  }
}
</style>
