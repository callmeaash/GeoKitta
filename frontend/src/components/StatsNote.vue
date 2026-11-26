<script setup>
defineProps({ stats: { type: Object, default: null } })
</script>

<template>
  <p v-if="stats" class="stats-note" title="How the spatial index answered this query">
    Spatial index: {{ stats.candidates.toLocaleString() }} candidate parcels,
    {{ stats.checked.toLocaleString() }} shape-checked, {{ stats.ms }} ms
  </p>
</template>
