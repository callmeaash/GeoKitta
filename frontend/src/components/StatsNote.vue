<script setup>
defineProps({ stats: { type: Object, default: null } })
</script>

<template>
  <p v-if="stats" class="stats-note" title="How the linear quadtree answered this query">
    Linear quadtree: {{ stats.rows_read.toLocaleString() }} index rows read,
    {{ stats.candidates.toLocaleString() }} candidates, {{ stats.checked.toLocaleString() }} shape-checked,
    {{ stats.ms }} ms
  </p>
</template>
