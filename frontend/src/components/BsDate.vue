<script setup>
import { computed } from 'vue'
import { formatAdLong, formatBsLong } from '../utils/bs.js'

/** A stored (AD) date shown in Bikram Sambat ("28 Kartik 2083"), with the AD date on hover or underneath. */
const props = defineProps({
  date: { type: String, default: null },
  showAd: { type: Boolean, default: false }
})
const ad = computed(() => (props.date ? String(props.date).slice(0, 10) : ''))
const bs = computed(() => formatBsLong(ad.value))
const adLong = computed(() => (ad.value ? formatAdLong(ad.value) : ''))
</script>

<template>
  <span v-if="!ad">—</span>
  <span v-else-if="!bs" class="bs-date">{{ adLong }} <small>AD</small></span>
  <span v-else class="bs-date" :class="{ stacked: showAd }" :title="`${adLong} AD`">
    <span class="bs">{{ bs }} <small>BS</small></span>
    <span v-if="showAd" class="ad">{{ adLong }} AD</span>
  </span>
</template>

<style scoped>
.bs-date { white-space: nowrap; font-variant-numeric: tabular-nums; }
.bs-date small { font-size: 0.72em; font-weight: 600; letter-spacing: 0.04em; color: var(--color-muted); }
.bs-date.stacked { display: inline-flex; flex-direction: column; gap: 2px; line-height: 1.25; }
.ad { font-size: 0.82em; font-weight: 400; color: var(--color-muted); }
</style>
