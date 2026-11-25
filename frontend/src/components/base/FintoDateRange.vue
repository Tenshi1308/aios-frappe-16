<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { VueDatePicker } from '@vuepic/vue-datepicker';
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
    placeholder: 'DD/MM/YYYY - DD/MM/YYYY',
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

const presetDates = computed(() => {
  const now = new Date();
  const y = now.getFullYear();
  const m = now.getMonth();
  const d = now.getDate();
  const today = new Date(y, m, d);
  const sevenDaysAgo = new Date(y, m, d - 6);
  const monthStart = new Date(y, m, 1);
  const prevMonthStart = new Date(y, m - 1, 1);
  const prevMonthEnd = new Date(y, m, 0);
  return [
    { label: 'Hari ini', value: [today, today] },
    { label: '7 hari', value: [sevenDaysAgo, today] },
    { label: 'Bulan ini', value: [monthStart, today] },
    { label: 'Bulan lalu', value: [prevMonthStart, prevMonthEnd] },
  ];
});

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
      :range="{ partialRange: true }"
      :preset-dates="presetDates"
      :action-row="{
        showSelect: true,
        showCancel: true,
        showNow: false,
        showPreview: false,
        selectBtnLabel: 'Pilih',
        cancelBtnLabel: 'Batal',
      }"
      :text-input="{
        format: ['dd/MM/yyyy', 'dd-MM-yyyy', 'dd MM yyyy', 'yyyy-MM-dd'],
        rangeSeparator: ' - ',
        enterSubmit: true,
        tabSubmit: true,
      }"
      :formats="{ input: 'dd/MM/yyyy' }"
      :input-attrs="{ clearable: false }"
      :time-config="{ enableTimePicker: false }"
      model-type="yyyy-MM-dd"
      :locale="idLocale"
      :dark="isDark"
      :disabled="disabled"
      :placeholder="placeholder"
      :aria-labels="{ input: ariaLabel }"
      teleport="body"
      @update:model-value="onRangeUpdate"
    />
  </div>
</template>
