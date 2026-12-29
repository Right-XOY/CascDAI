<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{ layout: string; fullPage?: boolean }>()
const overview = computed(() => props.layout === 'event-overview' || props.layout === 'home')
const table = computed(() => ['data', 'settings', 'users'].includes(props.layout))
</script>

<template>
  <div class="loading-skeleton stack" role="status" aria-label="正在读取数据" :data-layout="layout">
    <div v-if="overview || layout === 'event-warning'" class="panel between summary">
      <div class="row level">
        <i class="round" />
        <div class="stack tight grow">
          <i class="line" />
          <i />
        </div>
      </div>
      <div class="stack tight grow">
        <i v-if="!overview" class="heading" />
        <i class="line" />
      </div>
      <i class="action" />
    </div>

    <div v-if="overview" class="grid dashboard">
      <div class="stack">
        <div class="panel stack spatial">
          <div class="between">
            <i class="heading" />
            <i class="short" />
          </div>
          <i class="terrain-block grow" />
          <div class="between caption">
            <i class="line" />
            <i class="short" />
          </div>
        </div>
        <div class="panel stack">
          <i class="heading" />
          <div class="row stages"><i v-for="n in 4" :key="n" /></div>
        </div>
      </div>
      <div class="panel stack readings">
        <div class="between">
          <i class="heading" />
          <i class="short" />
        </div>
        <div class="between modes">
          <i class="round" />
          <i class="round" />
        </div>
        <div class="between grow" v-for="n in 5" :key="n">
          <div class="stack tight grow">
            <i class="line" />
            <i class="value" />
          </div>
          <i class="plot" />
        </div>
      </div>
    </div>

    <template v-else-if="layout === 'event-warning'">
      <div class="panel stack timeline">
        <div class="between">
          <i class="heading" />
          <i class="short" />
        </div>
        <i class="short" />
        <div class="window" v-for="n in 3" :key="n">
          <i />
          <i />
          <i />
        </div>
      </div>
      <div class="grid">
        <div class="panel stack actions">
          <i class="heading" />
          <i class="line" />
          <i class="value" />
          <i v-for="n in 4" :key="n" />
        </div>
        <div class="panel stack">
          <i class="heading" />
          <i class="chart" />
        </div>
      </div>
    </template>

    <template v-else-if="layout === 'event-simulation'">
      <div class="grid simulation">
        <div class="stack">
          <div class="panel stack tight grow">
            <div class="between">
              <i class="heading" />
              <i class="short" />
            </div>
            <i class="simulation-map grow" />
            <i class="line" />
            <div class="row">
              <i class="round" />
              <i class="grow" />
            </div>
          </div>
          <div class="grid">
            <div v-for="n in 2" :key="n" class="panel stack">
              <i class="heading" />
              <i class="value" />
              <i class="line" />
            </div>
          </div>
        </div>
        <div class="panel stack sliders">
          <i class="heading" />
          <i class="action" />
          <div v-for="n in 4" :key="n" class="stack tight">
            <div class="between">
              <i class="line" />
              <i class="value" />
            </div>
            <i />
          </div>
          <i class="control" />
        </div>
      </div>
    </template>

    <template v-else-if="layout === 'event-signals' || layout === 'knowledge'">
      <div v-if="fullPage || layout === 'event-signals'" class="between filters">
        <i class="action" />
        <i class="action" />
      </div>
      <div class="grid" :class="layout === 'knowledge' ? 'library' : 'signals'">
        <div v-for="n in 9" :key="n" class="panel stack tight tile">
          <div class="between">
            <i class="heading" />
            <i class="short" />
          </div>
          <template v-if="layout === 'event-signals'">
            <i class="value" />
            <div class="row bands"><i v-for="k in 4" :key="k" /></div>
            <i class="short" />
          </template>
          <template v-else>
            <i class="line" />
            <i />
            <i class="line" />
          </template>
          <i class="line" />
        </div>
      </div>
    </template>

    <template v-else-if="layout === 'events' || layout === 'event-reports'">
      <div v-if="fullPage" class="between" :class="{ panel: layout === 'event-reports' }">
        <i class="action" />
        <i class="action" />
      </div>
      <div v-if="layout === 'event-reports'" class="panel stack">
        <div class="between report" v-for="n in 3" :key="n">
          <div class="stack tight grow">
            <i class="heading" />
            <i class="line" />
          </div>
          <i class="action" />
        </div>
      </div>
      <template v-else>
        <div v-for="n in 3" :key="n" class="panel stack event">
          <div class="between">
            <i class="heading" />
            <i class="short" />
          </div>
          <i class="line" />
          <i class="short" />
        </div>
      </template>
    </template>

    <template v-else-if="table">
      <div v-if="fullPage && layout === 'settings'" class="between">
        <i class="action" />
        <i class="short" />
      </div>
      <div class="stack" :class="{ panel: fullPage || layout === 'settings' }">
        <div v-if="fullPage && layout !== 'settings'" class="between">
          <i class="heading" />
          <i class="action" />
        </div>
        <i class="control" />
        <div class="table-row" v-for="n in 5" :key="n">
          <i v-for="k in layout === 'settings' ? 5 : 6" :key="k" />
        </div>
      </div>
    </template>

    <template v-else>
      <i class="heading" />
      <i />
      <i />
      <i class="line" />
    </template>

    <div v-if="layout === 'event-warning' || layout === 'event-simulation'" class="panel stack">
      <div class="between">
        <i class="heading" />
        <i class="short" />
      </div>
      <i class="chart" />
      <i v-if="layout === 'event-warning'" class="line" />
    </div>
  </div>
</template>

<style scoped lang="scss">
.loading-skeleton {
  pointer-events: none;
  :where(i) {
    display: block;
    background: #e6e9ed;
    border-radius: 6px;
    height: 13px;
    flex-shrink: 0;
  }
  .heading,
  .value {
    background: #dce0e5;
    width: min(45%, 158px);
    height: 21px;
  }
  .line {
    width: 65%;
  }
  .short {
    width: min(25%, 114px);
  }
  .value {
    height: 30px;
    width: min(30%, 102px);
  }
  .grow {
    flex: 1;
  }
  .control,
  .action,
  .plot {
    height: 40px;
    border-radius: 8px;
  }
  .action {
    width: min(34%, 165px);
  }
  .plot {
    width: 32%;
  }
  .round {
    width: 44px;
    height: 44px;
    border-radius: 50%;
  }
}
.summary {
  min-height: 96px;
  gap: var(--gap);
  .level {
    width: 140px;
  }
}
.spatial {
  flex: 1;
  container-type: inline-size;
  .terrain-block {
    min-height: max(180px, 49cqw);
  }
}
.stages,
.bands {
  i {
    flex: 1;
  }
}
.stages {
  gap: clamp(16px, 3.3vw, 56px);
  i {
    height: 68px;
  }
}
.bands i {
  height: 7px;
}
.readings .grow.between {
  min-height: 68px;
}
.modes {
  width: min(216px, 100%);
  align-self: center;
  .round {
    width: 76px;
    height: 76px;
  }
}
.timeline {
  gap: 12px;
  > .short {
    align-self: flex-end;
    margin-block: 9px;
  }
  .window {
    display: grid;
    grid-template-columns: 76px 1fr 216px;
    gap: 16px;
    background: #f5f6f8;
    border-radius: 9px;
    padding: 18px 14px;
  }
}
.actions {
  min-height: 340px;
  justify-content: space-between;
}
.chart {
  height: 285px;
}
.simulation-map {
  height: auto;
  aspect-ratio: 100 / 61;
  min-height: 220px;
}
.sliders {
  justify-content: space-between;
  .tight {
    padding-block: 14px;
  }
}
.tile {
  min-height: 186px;
  justify-content: space-between;
}
.signals .tile {
  min-height: 252px;
}
.event {
  min-height: 150px;
  justify-content: space-between;
}
.report {
  min-height: 60px;
}
.table-row {
  display: grid;
  grid-auto-flow: column;
  grid-auto-columns: 1fr;
  gap: 5%;
  padding: 12px;
  i:nth-child(odd) {
    width: 75%;
  }
}
@media (min-width: 758px) and (max-height: 820px) {
  .summary {
    min-height: 82px;
    padding-block: 16px;
  }
  .readings .grow.between {
    min-height: 54px;
  }
  .dashboard .panel {
    padding-block: 16px;
  }
  .spatial .terrain-block {
    min-height: 44cqw;
  }
  .stages i {
    height: 55px;
  }
}
@container (max-width: 455px) {
  .spatial .terrain-block {
    min-height: 63cqw;
  }
  .spatial .caption {
    flex-direction: column;
    align-items: flex-start;
    justify-content: space-around;
    min-height: 58px;
  }
}
@media (max-width: 740px), (901px <= width < 960px) {
  [data-layout='event-warning'] .summary {
    min-height: 146px;
  }
  .summary {
    min-height: 118px;
    flex-wrap: wrap;
    .round {
      width: 38px;
      height: 38px;
    }
    .line {
      width: 100%;
    }
    > .grow {
      flex-basis: 100%;
      order: 1;
    }
  }
}
@media (max-width: 710px) {
  .timeline {
    > .short {
      align-self: flex-start;
    }
    .window {
      grid-template-columns: 65px 1fr;
      gap: 14px;
      i:last-child {
        grid-column: 1 / -1;
        width: 60%;
      }
    }
  }
  .table-row i:nth-child(n + 5) {
    display: none;
  }
}
@media (max-width: 600px) {
  .filters {
    flex-direction: column;
    align-items: flex-start;
    .action {
      width: 54%;
      &:first-child {
        width: 85%;
      }
    }
  }
  .signals .tile {
    min-height: 240px;
  }
  .stages i {
    height: 76px;
  }
}
</style>
