<script setup lang="ts">
import { computed, ref } from 'vue'
import { useQuery } from '@tanstack/vue-query'
import { ElDrawer } from 'element-plus'
import { Database, Workflow } from '@lucide/vue'
import { useApp } from '@/stores/app'
import { useAuth } from '@/stores/auth'
import { get, post, blob, all, type Page } from '@/api/client'
import { useJob, pending } from '@/queries/jobs'
import { time, jobNames, jobStatus } from '@/utils/format'
import { fail, success, confirmAction } from '@/utils/feedback'
import type { Job, Dataset } from '@/types/models'
import QueryState from '@/components/common/QueryState.vue'
import TabFade from '@/components/common/TabFade.vue'
import Pager from '@/components/common/Pager.vue'
const app = useApp(),
  auth = useAuth(),
  tab = ref('jobs'),
  page = ref(1),
  size = 12
const detail = ref<Dataset>(),
  log = ref(''),
  force = ref(false)
const { busy, error: jobError, start } = useJob()
const jobs = useQuery({
  queryKey: computed(() => ['jobs', app.id, page.value]),
  enabled: () => !!app.id && tab.value === 'jobs',
  queryFn: ({ signal }) =>
    get<Page<Job>>('/jobs', { event_id: app.id, page: page.value, page_size: size }, signal),
  refetchInterval: (q) => (q.state.data?.results.some(pending) ? 2500 : false),
})
const datasets = useQuery({
  queryKey: computed(() => ['datasets', app.id, page.value]),
  enabled: () => !!app.id && tab.value === 'datasets',
  queryFn: ({ signal }) =>
    get<Page<Dataset>>('/datasets', { event_id: app.id, page: page.value, page_size: size }, signal),
})
const sources = useQuery({
  queryKey: ['sources'],
  queryFn: ({ signal }) => all<{ id: string; name: string }>('/data-sources', {}, signal),
})
const name = (id: string) => sources.data.value?.find((s) => s.id === id)?.name || id
const active = computed(() => (tab.value === 'jobs' ? jobs : datasets))
function show(next: string) {
  tab.value = next
  page.value = 1
}
async function trigger(kind: string) {
  const recalculate = kind === 'analysis' && force.value
  const hint = recalculate ? '强制重算会创建并启用新的正式快照。' : ''
  if (!(await confirmAction(hint + '为“' + app.current?.name + '”提交' + jobNames[kind] + '任务？')))
    return
  show('jobs')
  await start('/events/' + app.id + '/' + kind + '-jobs', recalculate ? { force: true } : {}, () =>
    success('任务完成'),
  )
  force.value = false
}
async function action(job: Job, kind: string) {
  const path = '/jobs/' + job.id + '/' + kind
  try {
    if (kind === 'log') {
      log.value = await (await blob('/api/v1' + path)).text()
      return
    }
    if (!(await confirmAction((kind === 'cancel' ? '取消' : '重放') + '此任务？'))) return
    if (kind === 'cancel') {
      await post(path)
      await jobs.refetch()
    } else await start(path, {}, () => success('重放完成'))
  } catch (e) {
    fail(e)
  }
}
const duration = (j: Job) =>
  j.finished_at && j.started_at
    ? ((Date.parse(j.finished_at) - Date.parse(j.started_at)) / 1000).toFixed(1) + ' s'
    : '—'
</script>
<template>
  <section class="panel stack" v-if="app.id">
    <div class="between wrap">
      <div class="tabs">
        <button :aria-pressed="tab === 'jobs'" @click="show('jobs')">批处理任务</button>
        <button :aria-pressed="tab === 'datasets'" @click="show('datasets')">数据资产</button>
      </div>
      <div class="wrap" v-if="auth.expert && app.current?.status !== 'archived'">
        <button class="btn" :disabled="busy" @click="trigger('ingest')">
          <Database />
          接入数据
        </button>
        <label class="row">
          <input type="checkbox" v-model="force" :disabled="busy" />
          强制重算
        </label>
        <button class="btn primary" :disabled="busy" @click="trigger('analysis')">
          <Workflow />
          离线分析
        </button>
      </div>
    </div>
    <p v-if="busy" class="notice" role="status">任务执行中，请稍候…</p>
    <p v-if="jobError" class="error">{{ jobError }}</p>
    <TabFade :active="tab">
      <QueryState
        layout="data"
        :stale="!!active.data.value"
        :loading="active.isLoading.value"
        :error="active.error.value"
        @retry="active.refetch()"
      >
        <div class="scroll" v-if="active.data.value?.count">
          <table v-if="tab === 'jobs'">
            <thead>
              <tr>
                <th>类型</th>
                <th>创建时间</th>
                <th>状态</th>
                <th>进度</th>
                <th>耗时</th>
                <th>结果与操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="j in jobs.data.value?.results" :key="j.id">
                <td>
                  {{ jobNames[j.job_type] || j.job_type }}
                  <br />
                  <small>#{{ j.id.slice(0, 8) }}</small>
                </td>
                <td>{{ time(j.created_at) }}</td>
                <td>
                  <span class="tag" :class="j.status">{{ jobStatus[j.status] }}</span>
                </td>
                <td>{{ j.progress }}%</td>
                <td>{{ duration(j) }}</td>
                <td>
                  <p v-if="j.error_message">{{ j.error_message }}</p>
                  <router-link
                    v-if="j.result.snapshot_id && auth.expert"
                    class="text"
                    :to="{
                      name: 'event-simulation',
                      params: { eventId: app.id },
                      query: { snapshot: j.result.snapshot_id },
                    }"
                  >
                    快照 v{{ j.result.version }}
                  </router-link>
                  <router-link v-if="j.result.report_id" class="text" :to="app.link('event-reports')">
                    报告列表
                  </router-link>
                  <template v-if="auth.expert">
                    <button v-if="j.status === 'queued'" class="text" @click="action(j, 'cancel')">
                      取消
                    </button>
                    <button
                      v-if="['failed', 'succeeded'].includes(j.status)"
                      class="text"
                      @click="action(j, 'log')"
                    >
                      日志
                    </button>
                    <button
                      v-if="auth.admin && ['failed', 'cancelled'].includes(j.status)"
                      class="text"
                      :disabled="busy"
                      @click="action(j, 'replay')"
                    >
                      重放
                    </button>
                  </template>
                </td>
              </tr>
            </tbody>
          </table>
          <table v-else>
            <thead>
              <tr>
                <th>数据集</th>
                <th>类别</th>
                <th>来源</th>
                <th>状态</th>
                <th>入库时间</th>
                <th>详情</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="d in datasets.data.value?.results" :key="d.id">
                <td>{{ d.name }}</td>
                <td>{{ d.category }}</td>
                <td>{{ name(d.source) }}</td>
                <td>
                  <span class="tag" :class="d.status">
                    {{ d.status === 'ready' ? '已就绪' : d.status }}
                  </span>
                </td>
                <td>{{ time(d.ingested_at) }}</td>
                <td><button class="text" @click="detail = d">质量摘要</button></td>
              </tr>
            </tbody>
          </table>
        </div>
        <div class="empty" v-else-if="active.data.value">该事件暂无记录</div>
        <Pager v-model="page" :size="size" :count="active.data.value?.count || 0" />
      </QueryState>
    </TabFade>
    <ElDrawer
      :model-value="!!detail || !!log"
      :title="detail?.name || '任务日志'"
      size="500px"
      @close="
        () => {
          detail = undefined
          log = ''
        }
      "
    >
      <div class="stack" v-if="detail">
        <dl class="kv">
          <dt>采集区间</dt>
          <dd>{{ time(detail.temporal_start) }} 至 {{ time(detail.temporal_end) }}</dd>
          <dt>坐标系</dt>
          <dd>{{ detail.crs || '—' }}</dd>
          <dt>覆盖范围</dt>
          <dd>{{ detail.spatial_extent || '—' }}</dd>
          <dt>字节数</dt>
          <dd>{{ detail.size_bytes }}</dd>
          <dt>校验和</dt>
          <dd>{{ detail.checksum }}</dd>
        </dl>
        <h3>质量摘要</h3>
        <pre>{{ JSON.stringify(detail.quality_summary, null, 2) }}</pre>
      </div>
      <pre v-else>{{ log }}</pre>
    </ElDrawer>
  </section>
  <div class="empty panel" v-else>暂无事件</div>
</template>
