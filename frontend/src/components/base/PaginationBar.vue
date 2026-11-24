<script setup lang="ts">
import { computed } from 'vue';
import { formatNumber } from '../../utils/format';
import AppIcon from './AppIcon.vue';

const props = withDefaults(
  defineProps<{
    page: number;
    totalPages: number;
    loading?: boolean;
    ariaLabel?: string;
  }>(),
  {
    loading: false,
    ariaLabel: 'Navigasi halaman',
  },
);

const emit = defineEmits<{
  change: [page: number];
}>();

const safeTotalPages = computed(() => Math.max(1, props.totalPages));
const canPrev = computed(() => !props.loading && props.page > 1);
const canNext = computed(() => !props.loading && props.page < safeTotalPages.value);

function goTo(target: number) {
  if (target < 1 || target > safeTotalPages.value || props.loading) return;
  if (target === props.page) return;
  emit('change', target);
}
</script>

<template>
  <footer class="pg-bar" role="navigation" :aria-label="ariaLabel">
    <button
      class="pg-btn"
      type="button"
      aria-label="Halaman sebelumnya"
      :disabled="!canPrev"
      @click="goTo(page - 1)"
    >
      <AppIcon name="chevron-left" :size="14" />
    </button>
    <span class="pg-info">{{ formatNumber(page) }} / {{ formatNumber(safeTotalPages) }}</span>
    <button
      class="pg-btn"
      type="button"
      aria-label="Halaman berikutnya"
      :disabled="!canNext"
      @click="goTo(page + 1)"
    >
      <AppIcon name="chevron-right" :size="14" />
    </button>
  </footer>
</template>

<style scoped>
.pg-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: var(--space-6) var(--space-10);
  border: 1px dashed var(--line);
  border-radius: var(--radius-6);
  background: var(--surface-2);
  font-size: var(--fs-12);
  flex-shrink: 0;
  margin-top: auto;
}
.pg-info {
  color: var(--muted);
  font-weight: var(--fw-500);
  font-variant-numeric: tabular-nums;
}
.pg-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 28px;
  min-height: 28px;
  padding: var(--space-4) var(--space-8);
  border: 1px solid var(--line);
  border-radius: var(--radius-6);
  background: var(--surface);
  color: var(--fg);
  font: inherit;
  cursor: pointer;
  transition: background var(--dur-15) ease, opacity var(--dur-15) ease, transform var(--dur-12) ease;
}
.pg-btn:hover:not(:disabled) {
  background: var(--hover);
}
.pg-btn:active:not(:disabled) {
  transform: scale(0.97);
}
.pg-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
.pg-btn:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}
@media (prefers-reduced-motion: reduce) {
  .pg-btn:active {
    transform: none;
  }
}
</style>
