<script setup lang="ts">
import {
  BarController,
  BarElement,
  CategoryScale,
  Chart,
  LinearScale,
  Tooltip,
  type ChartConfiguration,
} from 'chart.js';
import { computed, onMounted, onUnmounted, ref, watch } from 'vue';
import type { MonthlySalesPoint } from '../../types';
import { formatCurrency } from '../../utils/format';

Chart.register(BarController, BarElement, CategoryScale, LinearScale, Tooltip);

const props = withDefaults(
  defineProps<{
    points: MonthlySalesPoint[];
    currency?: string;
  }>(),
  {
    currency: '',
  },
);

const canvasEl = ref<HTMLCanvasElement | null>(null);
const hasPoints = computed(() => props.points.length > 0);
const ariaSummary = computed(() =>
  hasPoints.value
    ? `Grafik penjualan ${props.points.length} bulan terakhir`
    : 'Belum ada data penjualan bulanan',
);

interface ChartPalette {
  accent: string;
  accentSoft: string;
  line: string;
  muted: string;
  fg: string;
  surface: string;
}

let chart: Chart<'bar'> | null = null;
let themeObserver: MutationObserver | null = null;
let colorSchemeQuery: MediaQueryList | null = null;

function readCssVar(styles: CSSStyleDeclaration, name: string): string {
  return styles.getPropertyValue(name).trim();
}

function readChartPalette(): ChartPalette {
  const styles = getComputedStyle(document.documentElement);
  return {
    accent: readCssVar(styles, '--accent'),
    accentSoft: readCssVar(styles, '--accent-soft'),
    line: readCssVar(styles, '--line'),
    muted: readCssVar(styles, '--muted'),
    fg: readCssVar(styles, '--fg'),
    surface: readCssVar(styles, '--surface'),
  };
}

function prefersReducedMotion(): boolean {
  return (
    typeof window !== 'undefined' &&
    typeof window.matchMedia === 'function' &&
    window.matchMedia('(prefers-reduced-motion: reduce)').matches
  );
}

function buildConfig(palette: ChartPalette): ChartConfiguration<'bar'> {
  return {
    type: 'bar',
    data: {
      labels: props.points.map((point) => point.label),
      datasets: [
        {
          label: 'Penjualan',
          data: props.points.map((point) => point.total),
          backgroundColor: palette.accentSoft,
          borderColor: palette.accent,
          borderWidth: 1.5,
          hoverBackgroundColor: palette.accent,
          hoverBorderColor: palette.accent,
          borderRadius: 6,
          maxBarThickness: 32,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: prefersReducedMotion() ? false : { duration: 180 },
      scales: {
        x: {
          grid: { display: false },
          border: { color: palette.line },
          ticks: {
            color: palette.muted,
            maxRotation: 0,
            autoSkip: true,
          },
        },
        y: {
          beginAtZero: true,
          border: { display: false },
          grid: { color: palette.line },
          ticks: {
            color: palette.muted,
            callback: (value) => formatCurrency(value, props.currency),
          },
        },
      },
      plugins: {
        legend: { display: false },
        tooltip: {
          backgroundColor: palette.surface,
          titleColor: palette.fg,
          bodyColor: palette.fg,
          borderColor: palette.line,
          borderWidth: 1,
          displayColors: false,
          padding: 10,
          callbacks: {
            label: (ctx) => (ctx.parsed.y == null ? '—' : formatCurrency(ctx.parsed.y, props.currency)),
          },
        },
      },
    },
  };
}

function applyPaletteToChart(palette: ChartPalette): void {
  if (!chart) return;
  const dataset = chart.data.datasets[0];
  if (dataset) {
    dataset.backgroundColor = palette.accentSoft;
    dataset.borderColor = palette.accent;
    dataset.hoverBackgroundColor = palette.accent;
    dataset.hoverBorderColor = palette.accent;
  }

  const scales = chart.options.scales;
  if (scales?.x) {
    if (scales.x.border) scales.x.border.color = palette.line;
    if (scales.x.ticks) scales.x.ticks.color = palette.muted;
  }
  if (scales?.y) {
    if (scales.y.grid) scales.y.grid.color = palette.line;
    if (scales.y.ticks) scales.y.ticks.color = palette.muted;
  }

  const tooltip = chart.options.plugins?.tooltip;
  if (tooltip) {
    tooltip.backgroundColor = palette.surface;
    tooltip.titleColor = palette.fg;
    tooltip.bodyColor = palette.fg;
    tooltip.borderColor = palette.line;
  }
}

function destroyChart(): void {
  if (chart) {
    chart.destroy();
    chart = null;
  }
}

function syncChart(mode?: 'none'): void {
  if (!hasPoints.value || !canvasEl.value) {
    destroyChart();
    return;
  }

  const palette = readChartPalette();
  if (!chart || chart.canvas !== canvasEl.value) {
    destroyChart();
    chart = new Chart(canvasEl.value, buildConfig(palette));
    return;
  }

  chart.data.labels = props.points.map((point) => point.label);
  const dataset = chart.data.datasets[0];
  if (dataset) {
    dataset.data = props.points.map((point) => point.total);
  }
  applyPaletteToChart(palette);
  chart.update(mode);
}

function onThemeOrBrandChange(): void {
  syncChart('none');
}

watch(
  () => [props.points, props.currency] as const,
  () => {
    syncChart();
  },
  { deep: true, flush: 'post' },
);

onMounted(() => {
  syncChart();

  if (typeof MutationObserver !== 'undefined') {
    themeObserver = new MutationObserver(() => {
      onThemeOrBrandChange();
    });
    themeObserver.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ['data-theme', 'data-brand'],
    });
  }

  if (typeof window !== 'undefined' && typeof window.matchMedia === 'function') {
    colorSchemeQuery = window.matchMedia('(prefers-color-scheme: dark)');
    colorSchemeQuery.addEventListener('change', onThemeOrBrandChange);
  }
});

onUnmounted(() => {
  if (themeObserver) {
    themeObserver.disconnect();
    themeObserver = null;
  }
  if (colorSchemeQuery) {
    colorSchemeQuery.removeEventListener('change', onThemeOrBrandChange);
    colorSchemeQuery = null;
  }
  destroyChart();
});
</script>

<template>
  <div v-if="hasPoints" class="sales-chart-wrap">
    <canvas ref="canvasEl" role="img" :aria-label="ariaSummary" />
  </div>
  <div v-else class="sales-chart-empty" role="status">
    Belum ada data penjualan bulanan.
  </div>
</template>
