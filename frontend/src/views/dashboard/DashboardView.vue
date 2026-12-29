<script setup lang="ts">
import { computed } from 'vue'
import {
  Map,
  Activity,
  ArrowUpRight,
  ChevronRight,
  GitFork,
  MountainSnow,
  Waypoints,
  Waves,
  CloudRainWind,
  MoveRight,
} from '@lucide/vue'
import { useApp } from '@/stores/app'
import { useReading } from '@/queries/disaster'
import { num } from '@/utils/format'
import WarningBanner from './WarningBanner.vue'
import DisasterMap from '@/components/map/DisasterMap.vue'
import ReadingPanel from '@/components/common/ReadingPanel.vue'
import SignalCard from '@/components/common/SignalCard.vue'
const app = useApp()
const { data, error, isLoading, refetch } = useReading('overview')
const p = computed(() => data.value?.plain)
</script>
<template>
  <ReadingPanel :loading="isLoading" :data="data" :error="error" @retry="refetch()">
    <template v-if="p">
      <WarningBanner :value="p" />
      <div class="dashboard grid">
        <div class="stack">
          <section class="panel stack tight spatial">
            <div class="panel-title">
              <h2>
                <Map />
                空间态势
              </h2>
              <router-link class="text" :to="app.link('event-simulation')">
                进入推演
                <ArrowUpRight />
              </router-link>
            </div>
            <DisasterMap :artifacts="p.artifacts" />
            <div class="distance">
              可能影响距离　
              <b>{{ p.envelope_km.map((n) => num(n)).join(' – ') }} km</b>
            </div>
          </section>
          <section class="panel chain">
            <div class="panel-title">
              <h2>
                <GitFork />
                灾害链阶段
              </h2>
            </div>
            <div class="chain-row">
              <template v-for="(name, i) in p.event.chain_stages" :key="name">
                <MoveRight v-if="i" class="arrow" />
                <div :class="{ match: p.phases.some((s) => s.includes(name)) }">
                  <component :is="[MountainSnow, Waypoints, Waves, CloudRainWind][i] || Activity" />
                  {{ name }}
                </div>
              </template>
            </div>
          </section>
        </div>
        <section class="panel keys">
          <div class="panel-title">
            <h2>
              <Activity />
              关键信号
            </h2>
            <router-link class="text" :to="app.link('event-signals')">
              全部信号
              <ChevronRight />
            </router-link>
          </div>
          <SignalCard
            compact
            v-for="item in p.signals"
            :signal="item"
            :key="item.metric_key"
            @click="
              $router.push({
                ...app.link('event-signals'),
                query: { ...app.query, metric: item.metric_key },
              })
            "
          />
        </section>
      </div>
    </template>
  </ReadingPanel>
</template>
<style scoped lang="scss">
.dashboard {
  grid-template-columns: minmax(0, 1.95fr) minmax(315px, 1fr);
}
.spatial {
  flex: 1;
  .panel-title {
    margin-bottom: 3px;
  }
  .distance {
    font-size: 13px;
  }
}
.chain-row {
  display: flex;
  align-items: center;
  gap: 8px;
  justify-content: space-between;
  div {
    flex: 1;
    border-radius: 9px;
    background: var(--base);
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    justify-content: center;
    gap: 7px;
    min-height: 54px;
    font-weight: 600;
    color: #596b67;
    padding: 8px 2px;
    &.match {
      background: var(--tint);
      color: var(--primary);
      box-shadow: inset 0 0 0 1px #a6d7c5;
    }
  }
  .arrow {
    color: #849691;
  }
}
.keys {
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  .panel-title {
    margin-bottom: 0;
  }
}
@media (max-width: 1100px) {
  .chain-row div {
    flex-direction: column;
    font-size: 13px;
  }
  .chain-row {
    gap: 4px;
  }
}
@media (max-width: 875px) {
  .dashboard {
    grid-template-columns: 1fr;
  }
  .chain-row .arrow {
    width: 13px;
  }
}
</style>
