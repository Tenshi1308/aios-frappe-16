<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { VueDatePicker } from '@vuepic/vue-datepicker';
import '@vuepic/vue-datepicker/dist/main.css';
import { id as idLocale } from 'date-fns/locale';
import { currentTheme, systemPrefersDark } from '../../utils/theme';

const props = withDefaults(
  defineProps<{
    dateFrom: string;
    dateTo: string;
    placeholder?: string;
    disabled?: boolean;
    ariaLabel?: string;
  }>(),
  {
    placeholder: 'YYYY-MM-DD – YYYY-MM-DD',
    disabled: false,
    ariaLabel: 'Rentang tanggal',
  },
);

const emit = defineEmits<{
  'update:range': [value: { dateFrom: string; dateTo: string }];
  error: [message: string];
}>();

const isDark = computed(
  () =>
    currentTheme.value === 'Dark' ||
    (currentTheme.value === 'Automatic' && systemPrefersDark.value),
);

const internalRange = ref<[string, string] | null>(
  props.dateFrom || props.dateTo ? [props.dateFrom || props.dateTo, props.dateTo || props.dateFrom] : null,
);

watch(
  () => [props.dateFrom, props.dateTo] as const,
  ([from, to]) => {
    if (!from && !to) {
      internalRange.value = null;
      return;
    }
    internalRange.value = [from || to, to || from];
  },
);

function onRangeUpdate(val: [string, string] | string[] | null) {
  emit('error', '');
  if (!val || !val.length) {
    internalRange.value = null;
    emit('update:range', { dateFrom: '', dateTo: '' });
    return;
  }
  const start = (val[0] ?? '').trim();
  const end = (val[1] ?? start).trim();
  if (start && end && start > end) {
    emit('error', 'Tanggal mulai tidak boleh melebihi tanggal akhir.');
    return;
  }
  internalRange.value = [start, end];
  emit('update:range', { dateFrom: start, dateTo: end });
}
</script>

<template>
  <div class="finto-date-range">
    <VueDatePicker
      :model-value="internalRange"
      range
      :text-input="{
        format: 'yyyy-MM-dd',
        rangeSeparator: ' – ',
        enterSubmit: true,
        tabSubmit: true,
      }"
      :formats="{ input: 'yyyy-MM-dd' }"
      :time-config="{ enableTimePicker: false }"
      model-type="yyyy-MM-dd"
      :locale="idLocale"
      :dark="isDark"
      :disabled="disabled"
      :placeholder="placeholder"
      :aria-labels="{ input: ariaLabel }"
      teleport="body"
      auto-apply
      @update:model-value="onRangeUpdate"
    />
  </div>
</template>
