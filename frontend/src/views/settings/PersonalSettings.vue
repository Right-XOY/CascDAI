<script setup lang="ts">
import { computed, onMounted, onBeforeUnmount, ref } from 'vue'
import { ElDrawer } from 'element-plus'
import { UserRound, KeyRound, Eye, EyeOff, LockKeyhole, Trash2, LoaderCircle } from '@lucide/vue'
import { get, patch } from '@/api/client'
import { useAuth } from '@/stores/auth'
import { invalidate } from '@/queries/queryClient'
import { roles } from '@/utils/format'
import { confirmAction, success } from '@/utils/feedback'
import type { Account } from '@/types/models'
import QueryState from '@/components/common/QueryState.vue'

const providers = { openai: 'OpenAI', deepseek: 'DeepSeek', platform: '平台服务' } as const
type Provider = keyof typeof providers
interface Self extends Account {
  llm: {
    platform_host: string
    platform_model: string
    personal: { provider: Provider; model: string; needs_key: boolean } | null
  }
}

defineEmits<{ closed: [] }>()
const auth = useAuth()
const open = ref(true)
const current = ref<Self>()
const displayName = ref('')
const org = ref('')
const provider = ref<Provider>('openai')
const model = ref('')
const key = ref('')
const reveal = ref(false)
const loading = ref(true)
const loadError = ref<Error>()
const issue = ref('')
const conflict = ref(false)
const saving = ref(false)
const request = new AbortController()
const saved = computed(() => current.value?.llm.personal)
const platform = computed(() => current.value?.llm.platform_host || '')
const initialProvider = computed(() => saved.value?.provider ?? (platform.value ? 'platform' : 'openai'))
const keepKey = computed(() => saved.value?.provider === provider.value && !saved.value.needs_key)
const host = computed(
  () =>
    ({
      platform: platform.value,
      openai: 'api.openai.com',
      deepseek: 'api.deepseek.com',
    })[provider.value],
)
function defaultModel(name: Provider) {
  if (name === saved.value?.provider) return saved.value.model
  return {
    openai: 'gpt-4.1-mini',
    deepseek: 'deepseek-flash',
    platform: current.value?.llm.platform_model || '',
  }[name]
}
const modelChanged = computed(
  () =>
    !!key.value ||
    provider.value !== initialProvider.value ||
    model.value.trim() !== defaultModel(initialProvider.value),
)
const changed = computed(
  () =>
    current.value &&
    (modelChanged.value ||
      displayName.value.trim() !== current.value.display_name ||
      org.value.trim() !== current.value.org),
)

function select(name: Provider) {
  provider.value = name
  model.value = defaultModel(name)
  clearKey()
  if (!conflict.value) issue.value = ''
}
function apply(user: Self) {
  current.value = user
  auth.me = user
  displayName.value = user.display_name
  org.value = user.org
  conflict.value = false
  select(initialProvider.value)
}
async function load() {
  loading.value = true
  loadError.value = undefined
  try {
    const user = await get<Self>('/users/me', undefined, request.signal)
    if (user.id === auth.me?.id) apply(user)
  } catch (e) {
    loadError.value = e as Error
  } finally {
    loading.value = false
  }
}
onMounted(load)
function clearKey() {
  key.value = ''
  reveal.value = false
}
onBeforeUnmount(() => {
  request.abort()
  clearKey()
})
async function save(remove = false) {
  const before = current.value
  if (!before || saving.value || conflict.value) return
  issue.value = ''
  if (remove && !(await confirmAction('移除个人 API Key 和模型设置？之后生成报告将跟随平台配置。')))
    return
  const fields: Record<string, unknown> = {}
  if (remove) fields.llm = null
  else {
    if (displayName.value.trim() !== before.display_name) fields.display_name = displayName.value.trim()
    if (org.value.trim() !== before.org) fields.org = org.value.trim()
    if (modelChanged.value) {
      if (!host.value) {
        issue.value = '平台服务暂不可用，请选择其他服务商'
        return
      }
      if (!key.value && !keepKey.value) {
        issue.value = '请为所选服务填写新的 API Key'
        return
      }
      fields.llm = {
        provider: provider.value,
        model: model.value.trim(),
        ...(key.value ? { api_key: key.value } : {}),
      }
    }
  }
  if (!Object.keys(fields).length) return
  saving.value = true
  reveal.value = false
  try {
    const updated = await patch<Self>('/users/me', fields, before.version)
    if (auth.me?.id !== before.id) return
    if (remove) {
      current.value = updated
      auth.me = updated
      select(initialProvider.value)
    } else apply(updated)
    void invalidate('accounts')
    success(remove ? '个人密钥已移除' : '个人设置已保存')
  } catch (e) {
    conflict.value = (e as { status?: number }).status === 409
    issue.value = (e as Error).message
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <ElDrawer
    v-model="open"
    title="个人设置"
    size="510px"
    class="personal-drawer"
    :close-on-click-modal="!saving"
    :close-on-press-escape="!saving"
    :show-close="!saving"
    @close="clearKey"
    @closed="$emit('closed')"
  >
    <QueryState :loading="loading" :error="loadError" @retry="load">
      <form v-if="current" id="personal-settings" class="fields" @submit.prevent="save()">
        <div class="identity row">
          <span class="avatar"><UserRound /></span>
          <div>
            <strong>{{ current.display_name || current.username }}</strong>
            <p>{{ current.username }} · {{ roles[current.role] }}</p>
          </div>
        </div>
        <div class="profile-fields">
          <label>
            显示名
            <input
              v-model="displayName"
              autocomplete="nickname"
              :disabled="saving"
              maxlength="80"
              placeholder="未填写时显示用户名"
            />
          </label>
          <label>
            所属单位
            <input
              v-model="org"
              autocomplete="organization"
              :disabled="saving"
              maxlength="128"
              placeholder="填写单位名称"
            />
          </label>
        </div>
        <section class="model-settings" aria-labelledby="model-heading">
          <div class="between">
            <h2 id="model-heading" class="row">
              <KeyRound />
              报告模型
            </h2>
            <button
              v-if="saved"
              type="button"
              class="text remove"
              :disabled="saving || conflict"
              @click="save(true)"
            >
              <Trash2 />
              移除密钥
            </button>
          </div>
          <p v-if="saved?.needs_key" class="notice">原密钥已不可用，请重新填写或移除。</p>
          <p v-else-if="saved" class="effective" role="status">
            当前使用个人密钥 · {{ providers[saved.provider] }} / {{ saved.model }}
          </p>
          <p v-else class="muted">当前跟随平台配置。模型不可用时，报告使用本地模板。</p>
          <fieldset :disabled="saving">
            <legend>服务商</legend>
            <div class="providers">
              <label
                v-for="(name, id) in providers"
                :key="id"
                :class="{ selected: id === provider, unavailable: id === 'platform' && !platform }"
              >
                <input
                  type="radio"
                  name="provider"
                  :checked="provider === id"
                  :value="id"
                  :disabled="id === 'platform' && !platform"
                  @change="select(id)"
                />
                {{ name }}
              </label>
            </div>
            <small v-if="!platform">平台服务尚未配置，可使用 OpenAI 或 DeepSeek。</small>
          </fieldset>
          <label>
            模型名称
            <input
              v-model="model"
              maxlength="160"
              :required="modelChanged"
              :disabled="saving"
              placeholder="输入服务商提供的模型名称"
              autocomplete="off"
              spellcheck="false"
            />
          </label>
          <div>
            <label for="personal-api-key">API Key</label>
            <div class="secret">
              <input
                id="personal-api-key"
                v-model="key"
                :type="reveal ? 'text' : 'password'"
                :placeholder="keepKey ? '已保存，留空保留原密钥' : '输入所选服务的 API Key'"
                autocomplete="new-password"
                autocapitalize="none"
                spellcheck="false"
                :disabled="saving"
                minlength="8"
                maxlength="2048"
                aria-describedby="key-hint"
              />
              <button
                type="button"
                class="icon"
                :aria-label="reveal ? '隐藏密钥' : '显示密钥'"
                :disabled="!key || saving"
                @click="reveal = !reveal"
              >
                <EyeOff v-if="reveal" />
                <Eye v-else />
              </button>
            </div>
            <small id="key-hint" class="row">
              <LockKeyhole />
              密钥加密保存，保存后无法查看原文。
            </small>
          </div>
          <p v-if="host" class="disclosure">
            生成报告时，事件摘要和相关知识卡片会发送至
            <b>{{ host }}</b>
            ，费用由个人密钥所属账户承担。
          </p>
        </section>
      </form>
    </QueryState>
    <template #footer>
      <p v-if="issue" class="error" role="alert">
        {{ issue }}
        <button v-if="conflict" type="button" class="text" @click="load">重新加载</button>
      </p>
      <div class="actions row">
        <button class="btn" type="button" :disabled="saving" @click="open = false">取消</button>
        <button
          class="btn primary ts-button"
          type="submit"
          form="personal-settings"
          :disabled="loading || !!loadError || saving || !changed || conflict"
        >
          <LoaderCircle v-if="saving" class="spin" />
          {{ saving ? '正在保存…' : '保存设置' }}
        </button>
      </div>
    </template>
  </ElDrawer>
</template>

<style scoped lang="scss">
.identity {
  gap: 14px;
  margin: 2px 0 22px;
  overflow-wrap: anywhere;
  .avatar {
    display: grid;
    place-items: center;
    width: 50px;
    height: 50px;
    flex: none;
    border-radius: 50%;
    background: var(--tint);
    color: var(--primary);
    svg {
      width: 24px;
      height: 24px;
    }
  }
  strong {
    font-size: 17px;
  }
  p {
    font-size: 13px;
    color: var(--muted);
    margin-top: 3px;
  }
}
.profile-fields {
  display: grid;
  grid-template-columns: 1fr 1.2fr;
  gap: 16px;
  label {
    min-width: 0;
  }
}
.model-settings {
  border-top: 1px solid var(--line);
  margin-top: 26px;
  padding-top: 24px;
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 18px;
  h2 svg,
  .effective {
    color: var(--primary);
  }
  .remove {
    color: var(--red);
  }
  p {
    font-size: 13px;
    overflow-wrap: anywhere;
  }
  .between + p {
    margin-top: -11px;
    margin-bottom: 0;
  }
}
fieldset,
legend {
  margin: 0;
  padding: 0;
  border: 0;
  min-width: 0;
}
legend {
  font-size: 13px;
  font-weight: 600;
  margin-bottom: 7px;
}
.providers {
  display: flex;
  padding: 4px;
  gap: 4px;
  background: var(--base);
  border-radius: 10px;
  label {
    flex: 1;
    cursor: pointer;
    position: relative;
    text-align: center;
    line-height: 34px;
    border-radius: 7px;
    color: var(--muted);
    &:hover:not(.unavailable) {
      color: var(--primary);
    }
    &:focus-within {
      outline: 2px solid var(--primary);
    }
    &.selected {
      color: var(--primary);
      background: white;
      box-shadow: 0 1px 4px #173d3530;
    }
    &.unavailable {
      cursor: not-allowed;
      opacity: 0.6;
    }
  }
  input {
    position: absolute;
    inset: 0;
    opacity: 0;
    margin: 0;
    cursor: inherit;
  }
}
small {
  display: flex;
  margin-top: 7px;
  gap: 5px;
  svg {
    width: 14px;
    height: 14px;
  }
}
.secret {
  position: relative;
  margin-top: 7px;
  input {
    padding-right: 45px;
  }
  button {
    position: absolute;
    right: 3px;
    top: 50%;
    transform: translateY(-50%);
  }
}
.disclosure {
  background: var(--base);
  color: var(--muted);
  line-height: 1.7;
  overflow-wrap: anywhere;
  border-radius: 9px;
  padding: 12px 14px;
}
.actions {
  justify-content: flex-end;
}
.error {
  margin-bottom: 10px;
  text-align: left;
}
@media (max-width: 460px) {
  .identity {
    margin: 0 0 14px;
  }
  .profile-fields {
    grid-template-columns: minmax(0, 1fr);
    gap: 12px;
  }
  .model-settings {
    margin-top: 18px;
    padding-top: 16px;
    gap: 14px;
    .between + p {
      margin-top: -6px;
    }
  }
  .disclosure {
    padding: 9px 12px;
    line-height: 1.5;
  }
  .actions button {
    min-height: 42px;
  }
  .actions .primary {
    flex: 1;
  }
}
</style>
