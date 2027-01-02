<script setup lang="ts">
import { computed, ref } from 'vue'
import { ElDrawer } from 'element-plus'
import { useQuery } from '@tanstack/vue-query'
import { useAuth } from '@/stores/auth'
import { useApp } from '@/stores/app'
import { all, patch, post } from '@/api/client'
import { invalidate } from '@/queries/queryClient'
import { confirmAction, success, fail } from '@/utils/feedback'
import { num, range } from '@/utils/format'
import type { Version, Rule, Policy, Assessment } from '@/types/models'
import QueryState from '@/components/common/QueryState.vue'
import ConditionEditor from './ConditionEditor.vue'
interface Prompt extends Version {
  key: string
  system_prompt: string
  description: string
}
const app = useApp(),
  auth = useAuth()
const event_type = app.current?.disaster_type || 'chain'
const rules = useQuery({
  queryKey: ['rules', event_type],
  queryFn: ({ signal }) => all<Rule>('/threshold-rules', { event_type }, signal),
})
const policies = useQuery({
  queryKey: ['policies', event_type],
  queryFn: ({ signal }) => all<Policy>('/warning-policies', { event_type }, signal),
})
const templates = useQuery({
  queryKey: ['templates'],
  queryFn: ({ signal }) => all<Prompt>('/prompt-templates', {}, signal),
  enabled: auth.admin,
})
const types = { rules: '阈值规则', policies: '预警策略', templates: '报告模板' }
const paths = {
  rules: '/threshold-rules/',
  policies: '/warning-policies/',
  templates: '/prompt-templates/',
}
type Tab = keyof typeof types
const tab = ref<Tab>('rules'),
  rule = ref<Rule>(),
  policy = ref<Policy>(),
  template = ref<Prompt>()
const active = computed(() => ({ rules, policies, templates })[tab.value])
const saving = ref(false),
  issue = ref(''),
  preview = ref<Assessment>(),
  previewing = ref(false)
const rows = computed<(Rule | Policy | Prompt)[]>(() => active.value.data.value || [])
const scope = (row: Rule | Policy | Prompt) =>
  'metric_key' in row ? row.metric_key : 'key' in row ? row.key : event_type
const related = (row: Rule | Policy | Prompt) => rows.value.filter((r) => scope(r) === scope(row))
const latest = (row: Rule | Policy | Prompt) => related(row)[0]?.id === row.id
function close() {
  rule.value = undefined
  policy.value = undefined
  template.value = undefined
  issue.value = ''
}
function edit(row: Rule | Policy | Prompt) {
  const clone = JSON.parse(JSON.stringify(row))
  if ('metric_key' in row) rule.value = clone
  else if ('levels' in row) policy.value = clone
  else template.value = clone
}
async function save() {
  const r = rule.value,
    p = policy.value,
    t = template.value,
    item = r || p || t
  if (!item) return
  saving.value = true
  issue.value = ''
  try {
    let payload: object
    if (r) {
      const bands = r.bands
      const sign = r.direction === 'higher_worse' ? 1 : -1
      if (bands.slice(2).some((b, i) => (b.value! - bands[i + 1].value!) * sign <= 0))
        throw new Error('三档边界需按风险方向严格递增或递减')
      payload = {
        plain_name: r.plain_name,
        unit: r.unit,
        direction: r.direction,
        bands,
        plain_meaning_template: r.plain_meaning_template,
        thresholds: bands.slice(1).map((b, i) => ({
          key: b.state,
          label: b.label,
          value: b.value,
          meaning: r.thresholds[i]?.meaning || '自定义边界',
        })),
      }
    } else if (p) payload = { name: p.name, levels: p.levels, window_rules: p.window_rules }
    else payload = { description: t!.description, system_prompt: t!.system_prompt }
    await patch(paths[tab.value] + item.id, payload, item.version)
    await active.value.refetch()
    close()
    preview.value = undefined
    success('已保存新版本，尚未启用')
  } catch (e) {
    issue.value = (e as Error).message
  } finally {
    saving.value = false
  }
}
async function activate(row: Rule | Policy | Prompt) {
  const version = related(row).find((r) => r.is_active)?.version || 0
  const path = paths[tab.value] + row.id + '/activate'
  if (
    !(await confirmAction(
      '将' + types[tab.value] + ' v' + row.version + ' 设为生效版本？此变更将影响后续评估或报告。',
    ))
  )
    return
  try {
    await post(path, { expected_version: version })
    await invalidate(tab.value, 'reading')
    success('版本已启用')
    preview.value = undefined
  } catch (e) {
    fail(e)
  }
}
async function test(row: Rule | Policy | Prompt) {
  const target = 'levels' in row ? row : policies.data.value?.find((p) => p.is_active)
  if (!target || !app.snapshot) return
  previewing.value = true
  try {
    preview.value = await post<Assessment>('/warning-policies/' + target.id + '/preview', {
      snapshot_id: app.snapshot.id,
      threshold_ids: 'metric_key' in row ? [row.id] : [],
    })
  } catch (e) {
    fail(e)
  } finally {
    previewing.value = false
  }
}
</script>
<template>
  <div class="stack">
    <div class="between wrap">
      <div class="tabs">
        <template v-for="(name, k) in types" :key="k">
          <button
            v-if="auth.admin || k !== 'templates'"
            :aria-pressed="tab === k"
            @click="
              () => {
                tab = k
                preview = undefined
              }
            "
          >
            {{ name }}
          </button>
        </template>
      </div>
      <small>
        {{ auth.admin ? '仅最新版本可修订，保存后需单独启用' : '专家可查看配置并试用当前快照预览' }}
      </small>
    </div>
    <section v-if="preview" class="panel stack tight" role="status">
      <div class="between">
        <h2>预览 · {{ preview.plain.level }} {{ preview.plain.label }}</h2>
        <button class="text" @click="preview = undefined">关闭</button>
      </div>
      <small>
        快照 v{{ preview.snapshot_version }} · 策略 v{{ preview.policy_version }} · 不写入正式评估
      </small>
      <div v-for="w in preview.plain.windows" :key="w.code" class="wrap">
        <span class="tag" :class="w.code">{{ w.label }}</span>
        {{ range(w.start, w.end) }}
        <small>{{ w.basis }}</small>
      </div>
    </section>
    <QueryState
      layout="settings"
      :stale="!!active.data.value"
      :loading="active.isLoading.value"
      :error="active.error.value"
      @retry="active.refetch()"
    >
      <section class="panel" v-if="rows.length">
        <div class="scroll">
          <table>
            <thead>
              <tr>
                <th>名称</th>
                <th>版本</th>
                <th>状态</th>
                <th>{{ tab === 'rules' ? '分档边界' : '主要内容' }}</th>
                <th>操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="r in rows" :key="r.id">
                <td>
                  <strong>{{ 'plain_name' in r ? r.plain_name : 'name' in r ? r.name : r.key }}</strong>
                  <br />
                  <small>{{ scope(r) }}</small>
                </td>
                <td>v{{ r.version }}</td>
                <td>
                  <span class="tag" :class="{ normal: r.is_active }">
                    {{ r.is_active ? '已启用' : '未启用' }}
                  </span>
                </td>
                <td v-if="'bands' in r">
                  {{
                    r.bands
                      .slice(1)
                      .map((b) => b.label + ' ' + num(b.value))
                      .join(' / ')
                  }}
                  {{ r.unit }}
                  <br />
                  <small>{{ r.direction === 'higher_worse' ? '越高风险越大' : '越低风险越大' }}</small>
                </td>
                <td v-else-if="'levels' in r">
                  {{ r.levels.map((l) => l.label).join(' · ') }}　有效期
                  {{ r.window_rules.validity_h }} h
                </td>
                <td v-else>{{ r.description || '解读模板' }}</td>
                <td>
                  <button class="text" @click="edit(r)">
                    {{ auth.admin && latest(r) ? '编辑' : '查看' }}
                  </button>
                  <button
                    v-if="tab !== 'templates'"
                    :disabled="!app.snapshot || previewing || !policies.data.value?.length"
                    class="text"
                    @click="test(r)"
                  >
                    预览
                  </button>
                  <button v-if="auth.admin && !r.is_active" class="text" @click="activate(r)">
                    启用
                  </button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
      <div class="empty panel" v-else-if="active.data.value">该灾种还没有配置</div>
    </QueryState>
    <ElDrawer
      :model-value="!!(rule || policy || template)"
      size="610px"
      @close="close"
      :title="types[tab] + ' · v' + (rule || policy || template)?.version"
    >
      <form @submit.prevent="save" v-if="rule || policy || template" class="stack">
        <fieldset
          class="stack fields"
          :disabled="!auth.admin || !latest((rule || policy || template)!) || saving"
        >
          <template v-if="rule">
            <label>
              通俗名称
              <input v-model.trim="rule.plain_name" required />
            </label>
            <div class="grid">
              <label>
                单位
                <input v-model.trim="rule.unit" />
              </label>
              <label>
                方向
                <select v-model="rule.direction">
                  <option value="higher_worse">越高风险越大</option>
                  <option value="lower_worse">越低风险越大</option>
                </select>
              </label>
            </div>
            <div v-for="(b, i) in rule.bands" :key="b.state" class="grid">
              <label>
                第 {{ i + 1 }} 档名称
                <input required v-model="b.label" />
              </label>
              <label v-if="i">
                入档边界
                <input type="number" step="any" required v-model.number="b.value" />
              </label>
            </div>
            <label>
              释义模板
              <textarea required v-model="rule.plain_meaning_template" rows="3"></textarea>
            </label>
            <small>分档只改变演示标尺，原始物理标定值保持不变。</small>
          </template>
          <template v-if="policy">
            <label>
              策略名称
              <input required v-model="policy.name" />
            </label>
            <div class="grid">
              <label>
                有效期（小时）
                <input
                  type="number"
                  min="1"
                  max="720"
                  required
                  v-model.number="policy.window_rules.validity_h"
                />
              </label>
              <label>
                准备期（小时）
                <input
                  type="number"
                  min="0"
                  max="720"
                  required
                  v-model.number="policy.window_rules.preparation_h"
                />
              </label>
              <label>
                安全余量（分钟）
                <input
                  type="number"
                  min="0"
                  max="1440"
                  required
                  v-model.number="policy.window_rules.margin_min"
                />
              </label>
            </div>
            <details v-for="level in policy.levels" :key="level.code">
              <summary>
                {{ level.code }} · {{ level.label }}　{{
                  level.review_status === 'draft' ? '示例内容，待专家审核' : ''
                }}
              </summary>
              <div class="stack">
                <label>
                  等级名称
                  <input required v-model="level.label" />
                </label>
                <ConditionEditor
                  :node="level.condition"
                  :depth="0"
                  :rules="rules.data.value?.filter((r) => r.is_active) || []"
                />
                <div v-for="(a, i) in level.actions" :key="i" class="box stack tight">
                  <label>
                    行动内容
                    <input v-model="a.text" required />
                  </label>
                  <div class="grid">
                    <label>
                      责任提示
                      <input v-model="a.owner_hint" required />
                    </label>
                    <label>
                      优先级
                      <input type="number" v-model.number="a.priority" required />
                    </label>
                  </div>
                  <button type="button" class="text" @click="level.actions.splice(i, 1)">
                    删除此行动
                  </button>
                </div>
                <button
                  class="btn"
                  type="button"
                  @click="
                    level.actions.push({ text: '', owner_hint: '', priority: level.actions.length + 1 })
                  "
                >
                  添加行动
                </button>
                <label>
                  审核状态
                  <select v-model="level.review_status">
                    <option value="draft">示例内容，待专家审核</option>
                    <option value="reviewed">已审核</option>
                  </select>
                </label>
              </div>
            </details>
          </template>
          <template v-if="template">
            <label>
              说明
              <input v-model="template.description" />
            </label>
            <label>
              系统提示词
              <textarea required maxlength="16000" rows="14" v-model="template.system_prompt"></textarea>
            </label>
          </template>
          <button v-if="auth.admin && latest((rule || policy || template)!)" class="btn primary">
            保存新版本
          </button>
        </fieldset>
        <p v-if="issue" class="error" role="alert">{{ issue }}</p>
      </form>
    </ElDrawer>
  </div>
</template>
<style scoped>
fieldset {
  margin: 0;
  padding: 0;
  border: none;
  min-width: 0;
}
</style>
