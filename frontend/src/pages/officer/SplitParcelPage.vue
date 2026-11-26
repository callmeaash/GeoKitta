<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { request } from '../../api.js'
import Icon from '../../components/Icon.vue'
import CoordinateEditor from '../../components/officer/CoordinateEditor.vue'
import PreviewMap from '../../components/officer/PreviewMap.vue'
import ValidationList from '../../components/officer/ValidationList.vue'
import { fmt, shareLabel } from '../../utils/format.js'

const route = useRoute()
const router = useRouter()
const id = Number(route.params.id)
const KINDS = ['childA', 'childB', 'childC']
const COLORS = ['#0F766E', '#2563EB', '#7C3AED']
const LETTERS = 'ABCDEFGHIJ'

const parcel = ref(null)
const owners = ref([])
const loadError = ref('')
const mode = ref('line') // 'line': enter the surveyed dividing line; 'corners': enter every corner of each part
const lines = ref([{ points: [], crs: 'utm' }])
const children = ref([{ points: [], crs: 'utm' }, { points: [], crs: 'utm' }])
const result = ref(null)
const checking = ref(false)
const saving = ref(false)
const errors = ref([])

onMounted(async () => {
  try {
    parcel.value = await request(`/api/parcels/${id}`)
    owners.value = (await request(`/api/officer/parcels/${id}/ownership`)).current
  } catch (e) {
    loadError.value = e.status === 404 ? 'This parcel is not active (it may already have been split).' : e.message
  }
})

const filled = c => c.points.filter(p => p[0] != null && p[1] != null)
const ready = computed(() => (mode.value === 'line'
  ? lines.value.every(l => filled(l).length >= 2)
  : children.value.every(c => filled(c).length >= 3)))
const kind = n => KINDS[n % KINDS.length]
const color = n => COLORS[n % COLORS.length]
const shapes = computed(() => [
  { geometry: parcel.value?.geometry, kind: 'parent' },
  ...(result.value?.children || []).map((c, n) => ({ geometry: c.geometry, kind: kind(n) })),
  ...(mode.value === 'line' ? (result.value?.lines || []).map(g => ({ geometry: g, kind: 'cut' })) : [])
])
const step = computed(() => (!ready.value ? 2 : result.value?.ok ? 4 : 3))

let timer
let seq = 0
watch([lines, children, mode], () => {
  result.value = null
  clearTimeout(timer)
  timer = setTimeout(runCheck, 400)
}, { deep: true })

const post = (url, payload) => request(url, {
  method: 'POST', credentials: 'include', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload)
})

async function runCheck() {
  if (!ready.value) return
  const mine = ++seq
  checking.value = true
  try {
    let r
    if (mode.value === 'line') {
      const crs = lines.value[0].crs
      if (lines.value.some(l => l.crs !== crs)) throw new Error('Use the same coordinate system for every dividing line.')
      r = await post(`/api/officer/parcels/${id}/split/line/check`, { lines: lines.value.map(filled), crs })
    } else {
      r = await post(`/api/officer/parcels/${id}/split/check`, { children: children.value.map(c => ({ points: filled(c), crs: c.crs })) })
    }
    if (mine === seq) result.value = r
  } catch (e) {
    if (mine === seq) {
      const title = mode.value === 'line' ? 'The line does not divide the parcel' : 'Cannot read the coordinates'
      result.value = { ok: false, children: [], checks: [{ id: 'input', status: 'fail', title, detail: e.message }] }
    }
  } finally {
    if (mine === seq) checking.value = false
  }
}

/** The children to save: the computed parcels in line mode, the typed ones otherwise. */
const saveBody = () => ({
  children: mode.value === 'line'
    ? result.value.children.map(c => ({ points: c.points, crs: 'wgs84' }))
    : children.value.map(c => ({ points: filled(c), crs: c.crs }))
})

async function save() {
  errors.value = []
  saving.value = true
  try {
    const res = await fetch(`/api/officer/parcels/${id}/split`, {
      method: 'POST', credentials: 'include', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(saveBody())
    })
    const data = await res.json()
    if (res.status === 201) {
      const kittas = data.children.map(c => c.kitta).join(', ')
      router.push({ path: `/officer/parcels/${id}`,
        query: { saved: `${data.parent_pin} split into kitta ${kittas}, case ${data.case_id}.` } })
    } else {
      errors.value = data.checks ? data.checks.filter(c => c.status === 'fail').map(c => c.title) : [data.detail]
    }
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <main class="page">
    <div class="page-head">
      <div>
        <div class="crumbs"><RouterLink to="/officer">Dashboard</RouterLink><Icon name="chevronRight" :size="12" /><RouterLink to="/officer/parcels">Find parcel</RouterLink><Icon name="chevronRight" :size="12" />
          <RouterLink :to="`/officer/parcels/${id}`">Kitta {{ parcel?.kitta || '…' }}</RouterLink><Icon name="chevronRight" :size="12" />Split</div>
        <h1 class="page-title">Split parcel (kitta kaat){{ parcel ? ` — Kitta ${parcel.kitta}` : '' }}</h1>
        <p class="page-sub"><span class="tag">Split</span> The parent is retired and each new parcel gets a new kitta number.</p>
      </div>
    </div>
    <div class="stepper" aria-label="Progress">
      <div class="step done"><span class="dot"><Icon name="check" :size="14" /></span>Select parent</div>
      <div class="step-line" :class="{ done: step > 2 }"></div>
      <div class="step" :class="step > 2 ? 'done' : 'current'"><span class="dot"><Icon v-if="step > 2" name="check" :size="14" /><template v-else>2</template></span>{{ mode === 'line' ? 'Dividing line' : 'Child coordinates' }}</div>
      <div class="step-line" :class="{ done: step > 3 }"></div>
      <div class="step" :class="step > 3 ? 'done' : step === 3 ? 'current' : ''"><span class="dot"><Icon v-if="step > 3" name="check" :size="14" /><template v-else>3</template></span>Validate</div>
      <div class="step-line" :class="{ done: step > 3 }"></div>
      <div class="step" :class="step === 4 ? 'current' : ''"><span class="dot">4</span>Confirm</div>
    </div>
    <div v-if="loadError" class="banner banner-error"><Icon name="alert" :size="16" /><span>{{ loadError }}</span></div>
    <div v-if="errors.length" class="banner banner-error"><Icon name="alert" :size="16" /><span>{{ errors.join(' ') }}</span></div>

    <div v-if="parcel" class="grid-2">
      <div class="stack">
        <section class="box">
          <div class="box-head"><h2 class="box-title"><Icon name="parcel" :size="18" />Parent parcel</h2><span class="tag">Will be retired</span></div>
          <dl class="kv wide" style="margin: 0">
            <dt>Kitta / PIN</dt><dd>{{ parcel.kitta }} · {{ parcel.pin }}</dd>
            <dt>Ward / sheet</dt><dd>Ward {{ parcel.ward }} · Map sheet {{ parcel.map_sheet }}</dd>
            <dt>Area</dt><dd>{{ fmt(parcel.boundary_area_m2) }} m²</dd>
            <dt>Owners</dt><dd>{{ owners.map(o => `${o.full_name} (${shareLabel(o.share)})`).join(', ') || '—' }}
              <span class="sub">The new parcels inherit the parent's owners and shares</span></dd>
          </dl>
        </section>

        <div class="seg split-mode" role="tablist" aria-label="How to enter the split">
          <button type="button" role="tab" :aria-selected="mode === 'line'" :class="{ on: mode === 'line' }" @click="mode = 'line'">
            <Icon name="ruler" :size="16" />Dividing line</button>
          <button type="button" role="tab" :aria-selected="mode === 'corners'" :class="{ on: mode === 'corners' }" @click="mode = 'corners'">
            <Icon name="split" :size="16" />Corners of each part</button>
        </div>

        <section v-if="mode === 'line'" class="box">
          <div class="box-head"><div><h2 class="box-title"><Icon name="ruler" :size="18" />Dividing line</h2>
            <p class="box-sub">The surveyed points along the new boundary, in order from one side of the parcel to the other.
              A bent line needs a point at every bend. The new parcels are worked out from it.</p></div></div>
          <details v-for="(l, n) in lines" :key="n" class="sec" open>
            <summary>Line {{ n + 1 }}
              <button v-if="lines.length > 1" class="icon-btn" type="button" style="margin-left: auto" :aria-label="`Remove line ${n + 1}`"
                      @click.prevent="lines.splice(n, 1)"><Icon name="x" :size="16" /></button></summary>
            <div class="sec-body"><CoordinateEditor v-model:points="l.points" v-model:crs="l.crs" line /></div>
          </details>
          <button v-if="lines.length < 3" class="link" type="button" @click="lines.push({ points: [], crs: lines[0].crs })">
            <Icon name="plus" :size="14" />Add another dividing line</button>
          <div v-if="result?.children?.length" class="pieces">
            <h3>New parcels</h3>
            <div v-for="(c, n) in result.children" :key="n" class="piece">
              <i class="dot-swatch" :style="{ background: color(n) + '55', border: `2px solid ${color(n)}` }"></i>
              <span>Parcel {{ LETTERS[n] }} — new kitta {{ c.kitta }}</span>
              <span class="tag">{{ fmt(c.area_m2) }} m²</span>
            </div>
          </div>
        </section>

        <section v-else class="box">
          <div class="box-head"><div><h2 class="box-title"><Icon name="split" :size="18" />Child parcels</h2>
            <p class="box-sub">Survey coordinates for every corner of each new parcel.</p></div></div>
          <details v-for="(c, n) in children" :key="n" class="sec" open>
            <summary><i class="dot-swatch" :style="{ background: color(n) + '55', border: `2px solid ${color(n)}` }"></i>
              Child {{ LETTERS[n] }}<template v-if="result?.children[n]"> — new kitta {{ result.children[n].kitta }}
                <span class="tag" style="margin-left: 8px">{{ fmt(result.children[n].area_m2) }} m²</span></template>
              <button v-if="children.length > 2" class="icon-btn" type="button" style="margin-left: auto" :aria-label="`Remove child ${LETTERS[n]}`"
                      @click.prevent="children.splice(n, 1)"><Icon name="x" :size="16" /></button></summary>
            <div class="sec-body"><CoordinateEditor v-model:points="c.points" v-model:crs="c.crs" /></div>
          </details>
          <button v-if="children.length < 6" class="link" type="button" @click="children.push({ points: [], crs: 'utm' })">
            <Icon name="plus" :size="14" />Add another child parcel</button>
        </section>
      </div>
      <div class="stack sticky">
        <section class="box">
          <div class="box-head"><h2 class="box-title"><Icon name="map" :size="18" />Preview</h2></div>
          <PreviewMap :shapes="shapes" :height="360">
            <span><i class="sw sw-old"></i>Parent</span><span v-if="mode === 'line'"><i class="sw sw-cut"></i>Dividing line</span>
            <span><i class="sw sw-childA"></i>{{ mode === 'line' ? 'Parcel A' : 'Child A' }}</span><span><i class="sw sw-childB"></i>{{ mode === 'line' ? 'Parcel B' : 'Child B' }}</span>
          </PreviewMap>
        </section>
        <section class="box">
          <div class="box-head"><h2 class="box-title"><Icon name="checkCircle" :size="18" />Validation</h2>
            <span v-if="result" class="status" :class="result.ok ? 'st-green' : 'st-red'">{{ result.ok ? 'All checks passed' : 'Fix the problems' }}</span></div>
          <ValidationList :checks="result?.checks || []" :busy="checking" />
        </section>
      </div>
    </div>

    <div v-if="parcel" class="footer-bar">
      <span class="left"><Icon name="info" :size="16" />The split is saved as one case: parent retired, new parcels created, lineage and owners recorded.</span>
      <RouterLink class="btn btn-ghost" :to="`/officer/parcels/${id}`">Cancel</RouterLink>
      <button class="btn btn-primary" :disabled="saving || !result?.ok" @click="save"><Icon name="check" :size="16" />{{ saving ? 'Saving…' : 'Confirm split' }}</button>
    </div>
  </main>
</template>

<style scoped>
.split-mode { display: inline-flex; gap: 4px; padding: 4px; border: 1px solid var(--color-border); border-radius: var(--radius-md); background: var(--color-bg); align-self: flex-start; }
.split-mode button { display: inline-flex; align-items: center; gap: 8px; padding: 8px 14px; border: 0; border-radius: 6px; background: transparent; color: var(--color-muted); font: inherit; font-weight: 600; cursor: pointer; }
.split-mode button.on { background: #fff; color: var(--color-primary); box-shadow: 0 1px 2px rgba(15, 23, 42, .08); }
.pieces { margin-top: 18px; border-top: 1px solid var(--color-border); padding-top: 14px; }
.pieces h3 { margin: 0 0 10px; font-size: 14px; color: var(--color-heading); }
.piece { display: flex; align-items: center; gap: 10px; padding: 6px 0; }
.piece .tag { margin-left: auto; }
</style>
