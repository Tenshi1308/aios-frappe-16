<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch, type CSSProperties } from 'vue';
import { usePetStore, type PetPosition } from '../../stores/pet';

const props = defineProps<{ narrow?: boolean }>();

const pet = usePetStore();

const layerEl = ref<HTMLElement | null>(null);
const bodyEl = ref<HTMLElement | null>(null);
const isDragging = ref(false);
const dragPos = ref<PetPosition | null>(null);
const lookOffset = ref<PetPosition>({ x: 0, y: 0 });
const reducedMotion = ref(false);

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

const ariaLabel = computed(() => STATE_LABELS[pet.state] ?? 'Pet Fino');

interface DragSession {
  pointerId: number;
  startX: number;
  startY: number;
  originLeft: number;
  originTop: number;
  moved: boolean;
}

let dragSession: DragSession | null = null;
let resizeObserver: ResizeObserver | null = null;
let motionQuery: MediaQueryList | null = null;
let lookRaf: number | null = null;
let pendingPointer: { clientX: number; clientY: number } | null = null;

function clampPosition(pos: PetPosition): PetPosition {
  const layer = layerEl.value;
  const body = bodyEl.value;
  if (!layer || !body) return pos;
  const maxX = Math.max(0, layer.clientWidth - body.offsetWidth);
  const maxY = Math.max(0, layer.clientHeight - body.offsetHeight);
  return {
    x: Math.min(Math.max(0, Math.round(pos.x)), maxX),
    y: Math.min(Math.max(0, Math.round(pos.y)), maxY),
  };
}

function reclampStoredPosition() {
  if (!pet.position) return;
  const clamped = clampPosition(pet.position);
  if (clamped.x !== pet.position.x || clamped.y !== pet.position.y) {
    pet.setPosition(clamped);
  }
}

const activePos = computed<PetPosition | null>(() => {
  const raw = dragPos.value ?? pet.position;
  return raw ? clampPosition(raw) : null;
});

const bodyStyle = computed<CSSProperties>(() => {
  const pos = activePos.value;
  if (!pos) return {};
  return {
    left: `${pos.x}px`,
    top: `${pos.y}px`,
    right: 'auto',
    bottom: 'auto',
  };
});

const lookStyle = computed<CSSProperties>(() => {
  if (reducedMotion.value || isDragging.value || pet.state === 'fallen' || pet.state === 'error') {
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

  const layerRect = layer.getBoundingClientRect();
  const bodyRect = body.getBoundingClientRect();
  const originLeft = activePos.value ? activePos.value.x : bodyRect.left - layerRect.left;
  const originTop = activePos.value ? activePos.value.y : bodyRect.top - layerRect.top;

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
  dragPos.value = clampPosition({
    x: dragSession.originLeft + dx,
    y: dragSession.originTop + dy,
  });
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
    pet.setPosition(clampPosition(finalPos));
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

function scheduleLookUpdate(event: PointerEvent) {
  if (reducedMotion.value || isDragging.value) return;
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

watch(
  () => props.narrow,
  () => {
    window.requestAnimationFrame(() => reclampStoredPosition());
  },
);

onMounted(() => {
  motionQuery = window.matchMedia('(prefers-reduced-motion: reduce)');
  updateMotionPreference();
  motionQuery.addEventListener?.('change', updateMotionPreference);

  window.addEventListener('pointermove', scheduleLookUpdate, { passive: true });
  window.addEventListener('resize', reclampStoredPosition, { passive: true });

  if (typeof ResizeObserver !== 'undefined' && layerEl.value) {
    resizeObserver = new ResizeObserver(() => reclampStoredPosition());
    resizeObserver.observe(layerEl.value);
  }
  reclampStoredPosition();
});

onUnmounted(() => {
  motionQuery?.removeEventListener?.('change', updateMotionPreference);
  window.removeEventListener('pointermove', scheduleLookUpdate);
  window.removeEventListener('resize', reclampStoredPosition);
  if (lookRaf !== null) {
    window.cancelAnimationFrame(lookRaf);
    lookRaf = null;
  }
  resizeObserver?.disconnect();
  resizeObserver = null;
});
</script>

<template>
  <div v-if="pet.visible" ref="layerEl" class="fino-pet-layer">
    <div
      ref="bodyEl"
      class="fino-pet-body"
      :class="[
        `is-${pet.state}`,
        {
          'is-narrow': narrow,
          'is-dragging': isDragging,
          'is-poking': pet.poking,
        },
      ]"
      :style="bodyStyle"
      role="button"
      tabindex="0"
      :aria-label="ariaLabel"
      :title="ariaLabel"
      :data-pet-state="pet.state"
      @pointerdown="onPointerDown"
      @pointermove="onPointerMove"
      @pointerup="onPointerUp"
      @pointercancel="onPointerCancel"
      @keydown.enter.prevent="pet.poke()"
      @keydown.space.prevent="pet.poke()"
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
  right: var(--space-18);
  bottom: var(--space-14);
  width: var(--pet-size);
  height: var(--pet-size);
  pointer-events: auto;
  touch-action: none;
  user-select: none;
  cursor: grab;
  border-radius: var(--radius-12);
  transform: translate3d(0, 0, 0);
}

.fino-pet-body.is-narrow {
  width: var(--pet-size-narrow);
  height: var(--pet-size-narrow);
}

.fino-pet-body.is-dragging {
  cursor: grabbing;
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
  .fino-pet-body .fino-pet-breath,
  .fino-pet-body .fino-pet-look {
    animation: none;
    transition: none;
    transform: none;
  }
}
</style>
