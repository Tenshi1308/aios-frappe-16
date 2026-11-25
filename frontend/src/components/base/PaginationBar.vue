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
