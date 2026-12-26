<script setup>
defineProps({ stats: { type: Object, default: null } })
</script>

<template>
  <p v-if="stats" class="stats-note" title="How this lookup was answered">
    {{ stats.rows_read.toLocaleString() }} index rows read,
    {{ stats.candidates.toLocaleString() }} {{ stats.candidates === 1 ? 'candidate' : 'candidates' }},
    {{ stats.checked.toLocaleString() }} shape-checked, {{ stats.ms }} ms
  </p>
</template>
