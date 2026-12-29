<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{ layout: string; fullPage?: boolean }>()
const overview = computed(() => props.layout === 'event-overview' || props.layout === 'home')
const table = computed(() => ['data', 'settings', 'users'].includes(props.layout))
</script>

<template>
  <div class="loading-skeleton stack" role="status" aria-label="正在读取数据" :data-layout="layout">
    <div v-if="overview || layout === 'event-warning'" class="panel between summary">
      <i class="round" />
      <div class="stack tight grow">
        <i class="heading" />
        <i class="line" />
      </div>
      <i class="action" />
    </div>

    <div v-if="overview" class="grid overview-grid">
      <div class="stack">
        <div class="panel stack spatial">
          <div class="between"><i class="heading" /><i class="short" /></div>
          <i class="terrain-block grow" />
          <div class="between"><i class="line" /><i class="short" /></div>
        </div>
        <div class="panel stack">
          <i class="heading" />
          <div class="row stages"><i v-for="n in 4" :key="n" /></div>
        </div>
      </div>
      <div class="panel stack readings">
        <div class="between"><i class="heading" /><i class="short" /></div>
        <i class="control" />
        <div class="between grow" v-for="n in 5" :key="n">
          <div class="stack tight grow"><i class="line" /><i class="value" /></div>
          <i class="plot" />
        </div>
      </div>
    </div>

    <template v-else-if="layout === 'event-warning'">
      <div class="panel stack timeline">
        <div class="between"><i class="heading" /><i class="short" /></div>
        <i class="short" />
        <div class="row" v-for="n in 3" :key="n">
          <i class="short" /><i class="grow" /><i class="short" />
        </div>
      </div>
      <div class="grid">
        <div class="panel stack">
          <i class="heading" /><i class="line" /><i class="control" /><i class="value" />
          <i v-for="n in 4" :key="n" />
        </div>
        <div class="panel stack"><i class="heading" /><i class="chart" /><i class="line" /></div>
      </div>
    </template>

    <template v-else-if="layout === 'event-simulation'">
      <i class="control" />
      <div class="grid simulation-grid">
        <div class="stack">
          <div class="panel stack grow">
            <div class="between"><i class="heading" /><i class="short" /></div>
            <i class="simulation-map grow" />
            <i class="line" />
            <div class="row"><i class="round" /><i class="grow" /></div>
          </div>
          <div class="grid">
            <div v-for="n in 2" :key="n" class="panel stack">
              <i class="heading" /><i class="value" /><i class="line" />
            </div>
          </div>
        </div>
        <div class="panel stack sliders">
          <i class="heading" />
          <div v-for="n in 4" :key="n" class="stack tight">
            <div class="between"><i class="line" /><i class="value" /></div>
            <i />
          </div>
          <i class="control" />
        </div>
      </div>
    </template>

    <template v-else-if="layout === 'event-signals' || layout === 'knowledge'">
      <div v-if="fullPage || layout === 'event-signals'" class="between">
        <i class="action" /><i class="action" />
      </div>
      <div class="grid" :class="layout === 'knowledge' ? 'library-grid' : 'signals-grid'">
        <div v-for="n in 9" :key="n" class="panel stack tile">
          <div class="between"><i class="heading" /><i class="short" /></div>
          <template v-if="layout === 'event-signals'">
            <i class="value" />
            <div class="row bands"><i v-for="k in 4" :key="k" /></div>
            <i class="short" />
          </template>
          <template v-else>
            <i class="line" /><i /><i class="line" />
          </template>
          <i class="line" />
        </div>
      </div>
    </template>

    <template v-else-if="layout === 'events' || layout === 'event-reports'">
      <div v-if="fullPage" class="between" :class="{ panel: layout === 'event-reports' }">
        <i class="action" /><i class="action" />
      </div>
      <div v-if="layout === 'event-reports'" class="panel stack">
        <div class="between report" v-for="n in 3" :key="n">
          <div class="stack tight grow"><i class="heading" /><i class="line" /></div>
          <i class="action" />
        </div>
      </div>
      <div v-else v-for="n in 3" :key="n" class="panel stack">
        <div class="between"><i class="heading" /><i class="short" /></div>
        <i class="line" /><i class="short" />
      </div>
    </template>

    <template v-else-if="table">
      <div v-if="fullPage && layout === 'settings'" class="between">
        <i class="action" /><i class="short" />
      </div>
      <div class="stack" :class="{ panel: fullPage || layout === 'settings' }">
        <div v-if="fullPage && layout !== 'settings'" class="between">
          <i class="heading" /><i class="action" />
        </div>
        <i class="control" />
        <div class="table-row" v-for="n in 5" :key="n">
          <i v-for="k in layout === 'settings' ? 5 : 6" :key="k" />
        </div>
      </div>
    </template>

    <template v-else>
      <i class="heading" /><i /><i /><i class="line" />
    </template>
  </div>
</template>

<style scoped lang="scss">
.loading-skeleton {
  pointer-events: none;
  i {
    display: block;
    background: #e6e9ed;
    border-radius: 6px;
    height: 13px;
    flex-shrink: 0;
  }
  .heading, .value {
    background: #dce0e5;
    width: min(45%, 158px);
    height: 21px;
  }
  .line { width: 65%; }
  .short { width: min(25%, 114px); }
  .value { height: 30px; width: min(30%, 102px); }
  .grow { flex: 1; }
  .control, .action, .plot { height: 40px; border-radius: 8px; }
  .action { width: min(34%, 165px); }
  .plot { width: 32%; }
  .round { width: 44px; height: 44px; border-radius: 50%; }
}
.summary {
  min-height: 96px;
  gap: var(--gap);
}
.spatial {
  flex: 1;
  container-type: inline-size;
  .terrain-block { min-height: max(180px, 49cqw); }
}
.stages, .bands {
  i { flex: 1; }
}
.stages i { height: 68px; }
.bands i { height: 7px; }
.readings .grow.between { min-height: 68px; }
.timeline {
  > .short { align-self: flex-end; }
  .row {
    background: #f5f6f8;
    border-radius: 9px;
    padding: 18px 14px;
  }
}
.chart { height: 285px; }
.simulation-map { height: auto; aspect-ratio: 1.65; min-height: 220px; }
.sliders {
  justify-content: space-between;
  .tight { padding-block: 14px; }
}
.tile { min-height: 225px; justify-content: space-between; }
.signals-grid .tile { min-height: 254px; }
.report { min-height: 60px; }
.table-row {
  display: grid;
  grid-auto-flow: column;
  grid-auto-columns: 1fr;
  gap: 5%;
  padding: 12px;
  i:nth-child(odd) { width: 75%; }
}
@media (min-width: 758px) and (max-height: 820px) {
  .summary { min-height: 82px; padding-block: 16px; }
  .readings .grow.between { min-height: 54px; }
  .overview-grid .panel { padding-block: 16px; }
  .spatial .terrain-block { min-height: 44cqw; }
}
@media (max-width: 740px) {
  .summary {
    flex-wrap: wrap;
    .round { width: 38px; height: 38px; }
    .line { width: 100%; }
    .grow { flex-basis: 100%; order: 1; }
  }
  .timeline .row { padding-block: 26px; }
  .table-row i:nth-child(n+5) { display: none; }
}
</style>
