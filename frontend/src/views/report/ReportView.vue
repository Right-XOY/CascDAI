<script setup lang="ts">
import { computed, ref } from 'vue'
import { useQuery } from '@tanstack/vue-query'
import { ElDrawer } from 'element-plus'
import { FilePlus2, FileText, Download, LoaderCircle } from '@lucide/vue'
import { useApp } from '@/stores/app'
import { get, type Page } from '@/api/client'
import { download } from '@/api/modules/report'
import { useJob } from '@/queries/jobs'
import { time } from '@/utils/format'
import type { Report } from '@/types/models'
import QueryState from '@/components/common/QueryState.vue'
import Pager from '@/components/common/Pager.vue'
import ReportReader from './ReportReader.vue'
const app = useApp(),
  page = ref(1),
  size = 10,
  selected = ref(''),
  format = ref('pdf'),
  status = ref('')
const { start, busy, error: jobError, job } = useJob()
const { data, error, isLoading, refetch } = useQuery({
  queryKey: computed(() => ['reports', app.id, page.value]),
  queryFn: ({ signal }) =>
    get<Page<Report>>('/events/' + app.id + '/reports', { page: page.value, page_size: size }, signal),
})
function generate() {
  status.value = '生成报告'
  void start('/events/' + app.id + '/reports', { snapshot_id: app.snapshot!.id }, (j) => {
    page.value = 1
    selected.value = j.result.report_id!
  })
}
function exportReport(id: string) {
  const ext = format.value
  status.value = '导出 ' + ext.toUpperCase()
  void start('/reports/' + id + '/export', { format: ext }, (j) =>
    download(j.result.download_url!, 'CascDAI-' + id.slice(0, 8) + '.' + ext),
  )
}
</script>
<template>
  <div class="stack">
    <div class="panel between wrap">
      <div class="stack tight">
        <h2>历史解读报告</h2>
        <small>
          {{
            app.snapshot
              ? '基于快照 v' +
                app.snapshot.version +
                ' 生成 · 评估 ' +
                time(app.snapshot.evaluation_time)
              : '暂无可用快照'
          }}
        </small>
      </div>
      <div class="wrap">
        <select v-model="format" aria-label="导出格式">
          <option value="pdf">PDF</option>
          <option value="html">HTML</option>
          <option value="md">Markdown</option>
        </select>
        <button class="btn primary" :disabled="!app.snapshot || busy" @click="generate">
          <FilePlus2 />
          生成报告
        </button>
      </div>
    </div>
    <div class="notice" v-if="busy" role="status">
      <LoaderCircle class="spin" />
      正在{{ status }}… {{ job?.progress || 0 }}%
    </div>
    <div class="error" role="alert" v-if="jobError">{{ jobError }}，请重试</div>
    <QueryState
      layout="event-reports"
      :loading="isLoading"
      :error="error"
      :stale="!!data"
      @retry="refetch()"
    >
      <section class="panel" v-if="data">
        <div class="empty" v-if="!data.count">
          <FileText />
          此事件还没有报告
        </div>
        <div class="report between wrap" v-for="r in data.results" :key="r.id">
          <div class="row">
            <FileText />
            <div>
              <h3>{{ r.title }}</h3>
              <small>
                {{ time(r.created_at) }}　{{
                  r.generated_by === 'llm' ? '模型生成' : '自动降级生成 · 模板'
                }}　{{ r.status === 'ready' ? '已完成' : r.status }}
              </small>
            </div>
          </div>
          <div class="row">
            <button class="btn" @click="selected = r.id">阅读</button>
            <button class="btn" :disabled="busy" @click="exportReport(r.id)">
              <Download />
              导出
            </button>
          </div>
        </div>
        <Pager v-model="page" :count="data.count" :size="size" />
      </section>
    </QueryState>
    <ElDrawer
      :model-value="!!selected"
      title="报告阅读"
      size="680px"
      destroy-on-close
      @close="selected = ''"
    >
      <ReportReader v-if="selected" :key="selected" :id="selected" />
    </ElDrawer>
  </div>
</template>
<style scoped>
.report {
  padding: 18px 0;
  gap: 14px;
}
.report:first-child {
  padding-top: 0;
}
.report:last-child {
  padding-bottom: 0;
}
.report + .report {
  border-top: 1px solid var(--line);
}
.report > .row:first-child > svg {
  width: 24px;
  height: 24px;
  color: var(--primary);
}
h3 {
  margin-bottom: 6px;
}
</style>
