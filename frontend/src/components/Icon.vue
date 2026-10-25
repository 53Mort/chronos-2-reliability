<template>
  <svg
    class="icon"
    :style="{ width: `${size}px`, height: `${size}px` }"
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    stroke-width="1.7"
    stroke-linecap="round"
    stroke-linejoin="round"
    aria-hidden="true"
    v-html="body"
  />
</template>

<script setup lang="ts">
import { computed } from 'vue'

const props = withDefaults(defineProps<{ name: string; size?: number }>(), { size: 18 })

const PATHS: Record<string, string> = {
  overview:
    '<rect x="3" y="3" width="7" height="7" rx="1.6"/><rect x="14" y="3" width="7" height="7" rx="1.6"/><rect x="3" y="14" width="7" height="7" rx="1.6"/><rect x="14" y="14" width="7" height="7" rx="1.6"/>',
  dataset:
    '<ellipse cx="12" cy="6" rx="8" ry="3"/><path d="M4 6v6c0 1.7 3.6 3 8 3s8-1.3 8-3V6"/><path d="M4 12v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6"/>',
  forecast: '<path d="M4 4v16h16"/><path d="M7.5 15l3.8-5 3.2 3 5-6"/>',
  compare:
    '<rect x="3" y="5" width="7" height="15" rx="1.6"/><rect x="14" y="9" width="7" height="11" rx="1.6"/>',
  shield:
    '<path d="M12 3l7 3v6c0 4.3-3 7.6-7 9-4-1.4-7-4.7-7-9V6l7-3z"/><path d="M9 12l2 2 4-4"/>',
  pulse: '<path d="M3 12h3l2.5-7 4 14 2.5-7h6"/>',
  bell: '<path d="M18 9a6 6 0 1 0-12 0c0 5-2 6-2 6h16s-2-1-2-6"/><path d="M10.5 20a2 2 0 0 0 3 0"/>',
  clock: '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
  settings:
    '<path d="M4 7h9M18 7h2M4 12h3M12 12h8M4 17h7M16 17h4"/><circle cx="15.5" cy="7" r="2"/><circle cx="9.5" cy="12" r="2"/><circle cx="13.5" cy="17" r="2"/>',
  layers:
    '<path d="M12 3l8 4.5-8 4.5-8-4.5L12 3z"/><path d="M4 12l8 4.5 8-4.5"/><path d="M4 16.5L12 21l8-4.5"/>',
  target: '<circle cx="12" cy="12" r="8.5"/><circle cx="12" cy="12" r="4.5"/><circle cx="12" cy="12" r="1"/>',
  trend: '<path d="M3 17l5-5 4 3 8-9"/><path d="M15 6h5v5"/>',
  alert: '<path d="M12 4l8.5 15H3.5L12 4z"/><path d="M12 10v4"/><path d="M12 16.8v.2"/>',
  cpu: '<rect x="7" y="7" width="10" height="10" rx="2"/><path d="M10 3v3M14 3v3M10 18v3M14 18v3M3 10h3M3 14h3M18 10h3M18 14h3"/>',
  check: '<path d="M5 12.5l4.5 4.5L19 7"/>',
  play: '<path d="M7.5 5l11 7-11 7V5z"/>',
  refresh: '<path d="M20 11a8 8 0 1 0-2.4 6.4"/><path d="M20 5v6h-6"/>',
  download: '<path d="M12 4v11"/><path d="M8 11l4 4 4-4"/><path d="M4 19h16"/>',
  search: '<circle cx="11" cy="11" r="6.5"/><path d="M16 16l4 4"/>',
  filter: '<path d="M4 5h16l-6 7v6l-4 2v-8L4 5z"/>',
  server:
    '<rect x="3" y="4" width="18" height="7" rx="2"/><rect x="3" y="13" width="18" height="7" rx="2"/><path d="M7 7.5h.01M7 16.5h.01"/>',
  zap: '<path d="M13 3L5 14h6l-1 7 8-11h-6l1-7z"/>',
  file: '<path d="M6 3h7l5 5v13H6V3z"/><path d="M13 3v5h5"/>',
  box: '<path d="M12 3l8 4.5v9L12 21l-8-4.5v-9L12 3z"/><path d="M4 7.5l8 4.5 8-4.5M12 12v9"/>',
  bolt: '<circle cx="12" cy="12" r="8.5"/><path d="M12.8 7l-4 6h3l-.8 4 4-6h-3l.8-4z"/>',
  upload: '<path d="M12 16V5"/><path d="M8 9l4-4 4 4"/><path d="M4 19h16"/>',
  grid: '<path d="M4 4h16v16H4z"/><path d="M4 10h16M10 4v16"/>',
}

const body = computed(() => PATHS[props.name] ?? PATHS.overview)
</script>
