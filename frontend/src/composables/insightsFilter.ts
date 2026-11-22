import { reactive } from 'vue';

/**
 * Filter bersama untuk window "Insight Proaktif" (tujuan tautan "Lihat semua
 * temuan" di ringkasan proaktif — Ten 22 Nov 16:22). Disetel dari query URL
 * `/?insights=1&date=…&rule_key=…` sebelum window dibuka, dibaca InsightsWindow
 * saat mount. Module-level karena wm.open dedup per id — hanya satu instance.
 */
export const insightsFilter = reactive<{ date: string; ruleKey: string }>({
  date: '',
  ruleKey: '',
});

export function setInsightsFilter(date: string, ruleKey: string) {
  insightsFilter.date = date;
  insightsFilter.ruleKey = ruleKey;
}
