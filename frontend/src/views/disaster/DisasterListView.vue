<script setup lang="ts">
import { computed, ref } from 'vue'
import { ElDialog } from 'element-plus'
import { Plus, ArrowRight, MapPin } from '@lucide/vue'
import { useQuery } from '@tanstack/vue-query'
import { all, post, patch, archive } from '@/api/client'
import { useApp } from '@/stores/app'
import { useAuth } from '@/stores/auth'
import { invalidate } from '@/queries/queryClient'
import { time } from '@/utils/format'
import { confirmAction, fail, success } from '@/utils/feedback'
import type { Disaster } from '@/types/models'
import QueryState from '@/components/common/QueryState.vue'
const app = useApp(),
  auth = useAuth()
const {
  data: regions,
  isLoading: loadingRegions,
  error: regionError,
  refetch: reloadRegions,
} = useQuery({
  queryKey: ['regions'],
  queryFn: ({ signal }) => all<{ id: string; name: string }>('/regions', {}, signal),
})
const search = ref(''),
  status = ref(''),
  saving = ref(false),
  error = ref('')
const names = { active: '使用中', archived: '已归档', draft: '草稿' }
const form = ref<{
  id?: string
  version?: number
  name: string
  region: string
  description: string
  date: string
  lon?: number
  lat?: number
  targetLon?: number
  targetLat?: number
  status: Disaster['status']
}>()
const list = computed(() =>
  app.list.filter(
    (e) => (!status.value || status.value === e.status) && e.name.includes(search.value.trim()),
  ),
)
function edit(e?: Disaster) {
  error.value = ''
  form.value = {
    id: e?.id,
    version: e?.version,
    status: e?.status || 'draft',
    name: e?.name || '',
    region: e?.region || regions.value?.[0]?.id || '',
    description: e?.description || '',
    date: e ? time(e.event_time).replace(' ', 'T') : '',
    ...e?.location,
  }
}
async function save() {
  const f = form.value!
  saving.value = true
  error.value = ''
  try {
    const fields = { name: f.name, region: f.region, description: f.description, status: f.status }
    if (f.id) await patch('/events/' + f.id, fields, f.version!)
    else
      await post('/events', {
        ...fields,
        location: { lon: f.lon, lat: f.lat },
        gully_location: typeof f.targetLon === 'number' ? { lon: f.targetLon, lat: f.targetLat } : null,
        chain_stages: ['冰崩', '碎屑流', '泥石流', '山洪'],
        event_time: f.date + ':00+08:00',
      })
    await invalidate('events')
    form.value = undefined
    success('已保存事件')
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    saving.value = false
  }
}
async function remove(e: Disaster) {
  if (!(await confirmAction('归档“' + e.name + '”后将停止接入、分析和重仿真，保留历史记录。确认归档？')))
    return
  try {
    await archive('/events/' + e.id, e.version)
    await invalidate('events')
    success('已归档')
  } catch (e) {
    fail(e)
  }
}
</script>
<template>
  <div class="stack">
    <div class="between wrap">
      <div class="wrap">
        <input type="search" aria-label="搜索事件" v-model="search" placeholder="搜索事件" />
        <select v-model="status" aria-label="事件状态">
          <option value="">全部状态</option>
          <option v-for="(v, k) in names" :key="k" :value="k">{{ v }}</option>
        </select>
      </div>
      <button v-if="auth.admin" class="btn primary" :disabled="!regions?.length" @click="edit()">
        <Plus />
        新建事件
      </button>
    </div>
    <div v-if="regionError" class="notice" role="alert">
      区域列表读取失败，{{ regionError.message }}
      <button class="btn" @click="reloadRegions()">重试</button>
    </div>
    <p v-else-if="auth.admin && regions && !regions.length" class="notice">
      当前没有可选区域，请先在后端登记区域。
    </p>
    <QueryState layout="events" :loading="loadingRegions">
      <section v-for="e in list" :key="e.id" class="panel stack tight">
        <div class="between wrap">
          <h2>{{ e.name }}</h2>
          <span class="tag" :class="{ normal: e.status === 'active' }">{{ names[e.status] }}</span>
        </div>
        <p class="muted row">
          <MapPin />
          {{ regions?.find((r) => r.id === e.region)?.name }} · {{ time(e.event_time) }} ·
          {{ e.location.lon }}°, {{ e.location.lat }}°
        </p>
        <p v-if="e.description">{{ e.description }}</p>
        <div class="wrap">
          <router-link :to="'/events/' + e.id + '/overview'" class="text">
            进入复盘
            <ArrowRight />
          </router-link>
          <div class="spacer"></div>
          <template v-if="auth.admin && e.status !== 'archived'">
            <button class="btn" :disabled="!regions?.length" @click="edit(e)">编辑</button>
            <button class="btn" @click="remove(e)">归档</button>
          </template>
        </div>
      </section>
      <div class="panel empty" v-if="!list.length">暂无匹配事件</div>
    </QueryState>
    <ElDialog
      :model-value="!!form"
      @close="form = undefined"
      :title="form?.id ? '编辑事件' : '新建链式灾害事件'"
      width="510px"
    >
      <form class="fields stack" v-if="form" @submit.prevent="save">
        <label>
          事件名称
          <input v-model.trim="form.name" required maxlength="160" />
        </label>
        <label>
          区域
          <select required v-model="form.region">
            <option v-for="r in regions" :key="r.id" :value="r.id">{{ r.name }}</option>
          </select>
        </label>
        <label>
          事件状态
          <select v-model="form.status">
            <option value="draft">草稿</option>
            <option value="active">使用中</option>
          </select>
        </label>
        <template v-if="!form.id">
          <label>
            事件时刻（北京时间）
            <input type="datetime-local" v-model="form.date" required />
          </label>
          <div class="grid">
            <label>
              源区经度
              <input type="number" min="-180" max="180" step="any" required v-model.number="form.lon" />
            </label>
            <label>
              源区纬度
              <input type="number" min="-90" max="90" step="any" required v-model.number="form.lat" />
            </label>
          </div>
          <div class="grid">
            <label>
              承灾体经度（可选）
              <input
                type="number"
                min="-180"
                max="180"
                step="any"
                :required="typeof form.targetLat === 'number'"
                v-model.number="form.targetLon"
              />
            </label>
            <label>
              承灾体纬度（可选）
              <input
                type="number"
                min="-90"
                max="90"
                step="any"
                :required="typeof form.targetLon === 'number'"
                v-model.number="form.targetLat"
              />
            </label>
          </div>
          <small>当前离线分析仅支持吉隆内置案例。</small>
        </template>
        <label>
          描述
          <textarea v-model="form.description"></textarea>
        </label>
        <p class="error" v-if="error">{{ error }}</p>
        <button class="btn primary" :disabled="saving">保存事件</button>
      </form>
    </ElDialog>
  </div>
</template>
