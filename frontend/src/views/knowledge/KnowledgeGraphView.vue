<script setup lang="ts">
import { computed, ref } from 'vue'
import { ElDrawer } from 'element-plus'
import { Plus, PencilLine, BookOpen } from '@lucide/vue'
import { post, patch } from '@/api/client'
import { useAuth } from '@/stores/auth'
import { useCards } from '@/queries/knowledge'
import { categories } from '@/utils/format'
import { success } from '@/utils/feedback'
import type { Knowledge } from '@/types/models'
import { invalidate } from '@/queries/queryClient'
import QueryState from '@/components/common/QueryState.vue'
import TabFade from '@/components/common/TabFade.vue'
const auth = useAuth(),
  { data, error, isLoading, refetch } = useCards()
const tab = ref(''),
  search = ref(''),
  form = ref<Knowledge>(),
  keys = ref(''),
  tags = ref(''),
  saving = ref(false),
  issue = ref('')
const cards = computed(() =>
  (data.value || []).filter(
    (c) =>
      (!tab.value || tab.value === c.category) &&
      [c.title, c.content, c.code, ...c.tags, ...c.metric_keys]
        .join(' ')
        .toLowerCase()
        .includes(search.value.trim().toLowerCase()),
  ),
)
function edit(c?: Knowledge) {
  issue.value = ''
  form.value = c
    ? { ...c }
    : {
        id: '',
        version: 0,
        is_active: false,
        title: '',
        category: tab.value || 'metric_glossary',
        metric_keys: [],
        tags: [],
        code: '',
        notice: '',
        review_status: 'draft',
        content: '',
      }
  keys.value = form.value.metric_keys.join(', ')
  tags.value = form.value.tags.join(', ')
}
const split = (s: string) => s.split(/[,，\s]+/).filter(Boolean)
async function save() {
  const { id, version, title, category, code, content, review_status } = form.value!
  const fields = {
    title,
    category,
    code,
    content,
    review_status,
    metric_keys: split(keys.value),
    tags: split(tags.value),
  }
  saving.value = true
  issue.value = ''
  try {
    if (id) await patch('/knowledge-cards/' + id, fields, version)
    else await post('/knowledge-cards', fields)
    await invalidate('cards')
    form.value = undefined
    success('已启用新版本，新生成的报告将使用此版本')
  } catch (e) {
    issue.value = (e as Error).message
  } finally {
    saving.value = false
  }
}
</script>
<template>
  <div class="stack">
    <div class="between wrap">
      <div class="tabs">
        <button :aria-pressed="!tab" @click="tab = ''">全部</button>
        <button
          v-for="(label, k) in categories"
          :key="k"
          :aria-pressed="tab === k"
          @click="tab = String(k)"
        >
          {{ label }}
        </button>
      </div>
      <div class="wrap">
        <input type="search" v-model="search" aria-label="搜索知识" placeholder="搜索标题、指标或标签" />
        <button class="btn primary" v-if="auth.expert" @click="edit()">
          <Plus />
          新建卡片
        </button>
      </div>
    </div>
    <QueryState
      layout="knowledge"
      :error="error"
      :loading="isLoading"
      :stale="!!data"
      @retry="refetch()"
    >
      <TabFade :active="tab">
        <div class="grid library" v-if="cards.length">
          <article v-for="c in cards" :key="c.id" class="panel stack tight">
            <div class="between">
              <small class="row">
                <BookOpen />
                {{ categories[c.category] }} · v{{ c.version }}
              </small>
              <button class="icon" v-if="auth.expert" :aria-label="'编辑' + c.title" @click="edit(c)">
                <PencilLine />
              </button>
            </div>
            <div class="wrap">
              <h2>{{ c.title }}</h2>
              <span class="tag watch" v-if="c.notice">{{ c.notice }}</span>
            </div>
            <p>{{ c.content }}</p>
            <div class="wrap" v-if="c.metric_keys.length">
              <span class="tag" v-for="k in c.metric_keys" :key="k">{{ k }}</span>
            </div>
          </article>
        </div>
        <div class="panel empty" v-else-if="data">未找到匹配卡片</div>
      </TabFade>
    </QueryState>
    <ElDrawer
      :model-value="!!form"
      :title="form?.id ? '修订卡片 v' + form.version : '新建知识卡片'"
      size="480px"
      @close="form = undefined"
    >
      <form class="stack fields" v-if="form" @submit.prevent="save">
        <label>
          唯一编码
          <input required :disabled="!!form.id" v-model.trim="form.code" maxlength="80" />
        </label>
        <label>
          分类
          <select v-model="form.category">
            <option v-for="(label, k) in categories" :key="k" :value="k">{{ label }}</option>
          </select>
        </label>
        <label>
          标题
          <input required v-model.trim="form.title" maxlength="140" />
        </label>
        <label>
          内容
          <textarea required rows="5" maxlength="4000" v-model.trim="form.content"></textarea>
        </label>
        <label>
          关联指标键（逗号分隔）
          <input v-model="keys" placeholder="api_30d, pdd_7d" />
        </label>
        <label>
          标签（逗号分隔）
          <input v-model="tags" />
        </label>
        <label>
          审核状态
          <select v-model="form.review_status">
            <option value="draft">待审核</option>
            <option value="reviewed">已审核</option>
          </select>
        </label>
        <small>保存后立即启用，新生成的报告将使用此版本。</small>
        <p class="error" v-if="issue">{{ issue }}</p>
        <button class="btn primary" :disabled="saving">保存并启用 v{{ form.version + 1 }}</button>
      </form>
    </ElDrawer>
  </div>
</template>
<style scoped>
article {
  overflow-wrap: anywhere;
}
article p {
  white-space: pre-line;
  flex: 1;
  line-height: 1.8;
}
</style>
