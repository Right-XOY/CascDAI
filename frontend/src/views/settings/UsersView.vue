<script setup lang="ts">
import { ref } from 'vue'
import { useQuery } from '@tanstack/vue-query'
import { ElDialog } from 'element-plus'
import { Plus } from '@lucide/vue'
import { all, post, patch } from '@/api/client'
import { useAuth } from '@/stores/auth'
import { roles } from '@/utils/format'
import { success } from '@/utils/feedback'
import type { Account } from '@/types/models'
import QueryState from '@/components/common/QueryState.vue'
const auth = useAuth()
const { data, isLoading, error, refetch } = useQuery({
  queryKey: ['accounts'],
  queryFn: ({ signal }) => all<Account>('/users', {}, signal),
})
const form = ref<Account>(),
  password = ref(''),
  issue = ref(''),
  saving = ref(false)
function edit(a?: Account) {
  form.value = a
    ? { ...a }
    : {
        id: 0,
        version: 0,
        username: '',
        display_name: '',
        role: 'field_officer',
        org: '',
        is_active: true,
      }
  issue.value = ''
  password.value = ''
}
async function save() {
  const a = form.value!
  saving.value = true
  issue.value = ''
  try {
    const fields = {
      org: a.org || undefined,
      display_name: a.display_name || undefined,
      ...(a.id === auth.me?.id ? {} : { role: a.role, is_active: a.is_active }),
      ...(password.value ? { password: password.value } : {}),
    }
    if (a.id) {
      const updated = await patch<Account>('/users/' + a.id, fields, a.version)
      if (a.id === auth.me?.id) auth.me = updated
    } else await post('/users', { ...fields, username: a.username })
    await refetch()
    form.value = undefined
    success('账号已保存')
  } catch (e) {
    issue.value = (e as Error).message
  } finally {
    saving.value = false
  }
}
</script>
<template>
  <section class="panel">
    <div class="panel-title">
      <h2>平台账号</h2>
      <button class="btn primary" @click="edit()">
        <Plus />
        新建账号
      </button>
    </div>
    <QueryState layout="users" :error="error" :loading="isLoading" :stale="!!data" @retry="refetch()">
      <div class="scroll" v-if="data">
        <table>
          <thead>
            <tr>
              <th>用户名</th>
              <th>显示名</th>
              <th>单位</th>
              <th>角色</th>
              <th>状态</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="a in data" :key="a.id">
              <td>{{ a.username }}</td>
              <td>{{ a.display_name || '—' }}</td>
              <td>{{ a.org || '—' }}</td>
              <td>{{ roles[a.role] }}</td>
              <td>
                <span class="tag" :class="{ normal: a.is_active }">
                  {{ a.is_active ? '启用' : '停用' }}
                </span>
              </td>
              <td><button class="text" @click="edit(a)">编辑</button></td>
            </tr>
          </tbody>
        </table>
      </div>
    </QueryState>
    <ElDialog
      :model-value="!!form"
      @close="
        () => {
          form = undefined
          password = ''
        }
      "
      width="440px"
      :title="form?.id ? '编辑账号' : '新建账号'"
    >
      <form class="stack fields" v-if="form" @submit.prevent="save">
        <label>
          用户名
          <input v-model.trim="form.username" :disabled="!!form.id" required maxlength="150" />
        </label>
        <label>
          显示名
          <input v-model.trim="form.display_name" maxlength="80" />
        </label>
        <label>
          所属单位
          <input v-model.trim="form.org" maxlength="128" />
        </label>
        <label>
          角色
          <select :disabled="form.id === auth.me?.id" v-model="form.role">
            <option v-for="(name, key) in roles" :key="key" :value="key">{{ name }}</option>
          </select>
        </label>
        <label>
          {{ form.id ? '新密码（留空不修改）' : '密码' }}
          <input
            autocomplete="new-password"
            type="password"
            v-model="password"
            :required="!form.id"
            minlength="10"
            maxlength="128"
            placeholder="至少 10 位"
          />
        </label>
        <label v-if="form.id !== auth.me?.id">
          <span class="row">
            <input type="checkbox" v-model="form.is_active" />
            启用账号
          </span>
        </label>
        <p class="error" v-if="issue">{{ issue }}</p>
        <button class="btn primary" :disabled="saving">保存</button>
      </form>
    </ElDialog>
  </section>
</template>
