<script setup lang="ts">
import { computed, ref } from 'vue'
import {
  Map,
  Activity,
  ArrowUpRight,
  ChevronRight,
  ChartSpline,
  Ruler,
  GitFork,
  MoveRight,
} from '@lucide/vue'
import { useApp } from '@/stores/app'
import { useReading } from '@/queries/disaster'
import { num, period, time } from '@/utils/format'
import WarningBanner from './WarningBanner.vue'
import SignalSparkline from './SignalSparkline.vue'
import ChainStage from './ChainStage.vue'
import DisasterMap from '@/components/map/DisasterMap.vue'
import ReadingPanel from '@/components/common/ReadingPanel.vue'
import SignalCard from '@/components/common/SignalCard.vue'
import './font.css'

const app = useApp()
const { data, error, isLoading, refetch } = useReading('overview')
const p = computed(() => data.value?.plain)
const {
  data: signals,
  isLoading: loadingSignals,
  error: signalError,
  refetch: reloadSignals,
} = useReading('signals')
const showTrends = ref(true)
const displayChart = computed(() => showTrends.value && (!signalError.value || !!signals.value))
const changePeriod = computed(() => {
  const periods = [...new Set(p.value?.signals.map((item) => item.trend.period))]
  return periods.length === 1 && periods[0] !== 'static' ? period(periods[0]) + '变化' : '变化'
})
const histories = computed(() => {
  const rulers = signals.value?.technical.rulers
  return Object.fromEntries(
    (p.value?.signals || []).map(({ metric_key }) => [metric_key, rulers?.[metric_key]?.history || []]),
  )
})
// Align all visible histories on the same dates, including series starting later.
const start = computed(() => {
  const timestamps = Object.values(histories.value)
    .flat()
    .map((point) => Date.parse(point.time))
  return timestamps.length ? Math.min(...timestamps) : 0
})
const day = (iso: string) => time(iso, true).slice(0, 5).replace('-', '/')
</script>
<template>
  <ReadingPanel :loading="isLoading" :data="data" :error="error" @retry="refetch()">
    <template v-if="p && data">
      <WarningBanner :value="p" />
      <div class="dashboard grid">
        <div class="stack">
          <section class="panel spatial">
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
            <DisasterMap :artifacts="p.artifacts" overview>
              <div class="distance" v-if="p.envelope_km.length">
                可能影响距离
                <b>{{ p.envelope_km.map((n) => num(n)).join(' – ') }}</b>
                km
              </div>
            </DisasterMap>
          </section>
          <section v-if="p.event.chain_stages.length" class="panel chain">
            <div class="panel-title">
              <h2>
                <GitFork />
                灾害链阶段
              </h2>
              <small v-if="p.phases.length">双轨推演末态</small>
            </div>
            <ol class="chain-row">
              <li
                v-for="(name, index) in p.event.chain_stages"
                :key="name"
                :class="{ match: p.phases.some((phase) => phase.includes(name)) }"
              >
                <MoveRight class="arrow" v-if="index" aria-hidden="true" />
                <ChainStage :name="name" />
                <span>{{ name }}</span>
              </li>
            </ol>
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
          <template v-if="p.signals.length">
            <div class="modes" role="group" aria-label="信号显示方式">
              <button :aria-pressed="showTrends" @click="showTrends = true">
                <ChartSpline />
                近期走势
              </button>
              <button :aria-pressed="!showTrends" @click="showTrends = false">
                <Ruler />
                阈值标尺
              </button>
            </div>
            <div v-if="showTrends && signalError" class="notice">
              {{ signals ? '走势未更新' : '未能读取走势，已显示标尺' }}
              <button class="text" @click="reloadSignals()">重试</button>
            </div>
            <small class="between signal-head">
              <span>读数与{{ changePeriod }}</span>
              <span v-if="!displayChart">单项档位</span>
              <span v-else-if="start">
                {{ day(new Date(start).toISOString()) }} – {{ day(data.evaluation_time) }}
              </span>
            </small>
            <SignalCard
              v-for="item in p.signals"
              :key="item.metric_key"
              compact
              :signal="item"
              @click="
                $router.push({
                  ...app.link('event-signals'),
                  query: { ...app.query, metric: item.metric_key },
                })
              "
            >
              <template v-if="displayChart" #visual>
                <span v-if="loadingSignals" class="skeleton" aria-label="读取走势中"></span>
                <SignalSparkline
                  v-else
                  :history="histories[item.metric_key]"
                  :start="start"
                  :end="Date.parse(data.evaluation_time)"
                />
              </template>
            </SignalCard>
          </template>
          <p v-else class="empty">此快照没有关键信号</p>
        </section>
      </div>
    </template>
  </ReadingPanel>
</template>
<style scoped lang="scss">
.dashboard {
  grid-template-columns: minmax(0, 1.85fr) minmax(320px, 1fr);
  font-family: 'Public Sans', 'Microsoft YaHei UI', 'PingFang SC', 'Microsoft YaHei', sans-serif;
  --pad: clamp(16px, 1.5vw, 24px);
  .panel {
    padding-block: 0;
    box-shadow: 0 2px 5px #12352c05;
  }
  .panel-title {
    margin: 0;
    min-height: 60px;
    flex: none;
  }
  h2 {
    font-size: 18px;
  }
  .text {
    gap: 5px;
  }
}
.spatial,
.keys {
  display: flex;
  flex-direction: column;
}
.spatial {
  flex: 1;
}
.distance {
  font-size: 13px;
  color: var(--muted);
  white-space: nowrap;
  b {
    margin-left: 5px;
    color: var(--ink);
    font-size: 16px;
    font-weight: 650;
  }
}
.chain small {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  &::before {
    content: '';
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: #12816e;
  }
}
.chain-row {
  --connector: clamp(26px, 3.3vw, 56px);
  list-style: none;
  padding: 0 0 20px;
  display: flex;
  align-items: center;
  gap: var(--connector);
  li {
    flex: 1;
    min-width: 0;
    position: relative;
    background: #f3f6f6;
    border-radius: 9px;
    min-height: 70px;
    color: #56676a;
    font-size: 15px;
    padding: 8px 4px;
    font-weight: 600;
    display: flex;
    justify-content: center;
    align-items: center;
    gap: 8px;
    &.match {
      background: #e6f5ef;
      color: #086757;
      box-shadow: inset 0 0 0 1px #abdad0;
      &::after {
        content: '';
        position: absolute;
        top: 7px;
        right: 7px;
        width: 6px;
        height: 6px;
        border-radius: 50%;
        background: #12816e;
      }
    }
  }
  .arrow {
    position: absolute;
    right: 100%;
    top: 50%;
    transform: translateY(-50%);
    width: var(--connector);
    height: 23px;
    color: #819b95;
  }
}
.keys {
  .signal-head {
    margin: 13px 0 1px;
    font-size: 12px;
  }
  .notice {
    justify-content: space-between;
    padding: 4px 10px;
    margin: 8px 0 0;
    font-size: 13px;
  }
  .skeleton {
    min-height: 36px;
    border-radius: 4px;
  }
}
.modes {
  display: flex;
  padding: 4px;
  border-radius: 9px;
  background: #f0f4f3;
  button {
    display: flex;
    flex: 1;
    place-content: center;
    align-items: center;
    gap: 7px;
    font-weight: 550;
    font-size: 13px;
    min-height: 32px;
    color: #526761;
    border-radius: 6px;
    svg {
      width: 16px;
      height: 16px;
    }
    &:hover {
      color: var(--primary);
    }
    &[aria-pressed='true'] {
      color: var(--primary);
      background: white;
      box-shadow: 0 1px 4px #183b3221;
    }
  }
}
@media (max-width: 1290px) {
  .dashboard {
    --gap: 16px;
  }
  .chain-row li {
    flex-direction: column;
    font-size: 14px;
    padding-block: 6px;
    gap: 1px;
  }
}
@media (max-width: 757px), (901px <= width < 962px) {
  .dashboard {
    grid-template-columns: minmax(0, 1fr);
  }
}
@media (min-width: 758px) and (max-height: 820px) {
  .dashboard {
    --gap: 14px;
    .panel-title {
      min-height: 48px;
    }
  }
  .chain-row {
    padding-bottom: 14px;
    li {
      min-height: 58px;
    }
  }
  .keys .signal-head {
    margin-top: 9px;
  }
}
@media (max-width: 600px) {
  .dashboard {
    --pad: 14px;
    --gap: 14px;
    .panel-title {
      min-height: 54px;
    }
    h2 {
      font-size: 16px;
    }
  }
  .chain-row {
    --connector: 16px;
    padding-bottom: 14px;
    li {
      font-size: 13px;
      gap: 3px;
    }
  }
  .modes button {
    min-height: 38px;
  }
}
</style>
