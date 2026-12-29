<script setup lang="ts">
import { computed, ref } from 'vue'
import { ElDrawer } from 'element-plus'
import { useRoute, useRouter } from 'vue-router'
import { useReading } from '@/queries/disaster'
import SignalCard from '@/components/common/SignalCard.vue'
import SignalDetails from './SignalDetails.vue'
import ReadingPanel from '@/components/common/ReadingPanel.vue'
import TabFade from '@/components/common/TabFade.vue'
const { data, isLoading, error, refetch } = useReading('signals')
const filter = ref('全部'),
  search = ref(''),
  route = useRoute(),
  router = useRouter()
const list = computed(() =>
  (data.value?.plain.items || []).filter(
    (i) =>
      i.plain_name.includes(search.value.trim()) &&
      (filter.value === '全部' ||
        (filter.value === '接近临界'
          ? i.state === 'watch'
          : filter.value === '上升中'
            ? i.trend.direction === 'up'
            : filter.value === '下降'
              ? i.trend.direction === 'down'
              : ['static', 'stable', 'flat'].includes(i.trend.direction))),
  ),
)
const signal = computed(() => data.value?.technical.rulers[String(route.query.metric)])
function open(metric?: string) {
  void router.replace({ query: { ...route.query, metric } })
}
</script>
<template>
  <ReadingPanel :loading="isLoading" :data="data" :error="error" @retry="refetch()">
    <div class="between wrap">
      <div class="tabs">
        <button
          v-for="tab in ['全部', '上升中', '接近临界', '稳定', '下降']"
          :key="tab"
          :aria-pressed="tab === filter"
          @click="filter = tab"
        >
          {{ tab }}
        </button>
      </div>
      <input aria-label="搜索信号" v-model="search" placeholder="搜索信号名称" type="search" />
    </div>
    <TabFade :active="filter">
      <div class="grid signals" v-if="list.length">
        <SignalCard
          v-for="item in list"
          :key="item.metric_key"
          :signal="item"
          @click="open(item.metric_key)"
        />
      </div>
      <div class="panel empty" v-else>没有匹配的信号</div>
    </TabFade>
    <ElDrawer
      :model-value="!!signal"
      size="520px"
      :title="signal?.plain_name"
      destroy-on-close
      @close="open()"
    >
      <SignalDetails
        v-if="signal"
        :key="signal.metric_key"
        :signal="signal"
        :rank="data?.technical.signals.items.find((i) => i.key === signal?.metric_key)?.rank"
      />
    </ElDrawer>
  </ReadingPanel>
</template>
