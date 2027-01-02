<script setup lang="ts">
import { computed, watch, ref, onBeforeUnmount, shallowRef } from 'vue'
import {
  useRouter,
  useRoute,
  onBeforeRouteUpdate,
  type RouteLocationNormalized,
  isNavigationFailure,
  NavigationFailureType,
} from 'vue-router'
import {
  LayoutDashboard,
  ChartNoAxesCombined,
  TriangleAlert,
  Route,
  FileText,
  Database,
  Layers3,
  LibraryBig,
  Settings2,
  LogOut,
  MapPin,
  ChevronDown,
  CalendarClock,
  Menu,
  UsersRound,
  UserRound,
  PanelLeftClose,
  PanelLeftOpen,
  X,
  History,
  RefreshCw,
  FolderOpen,
} from '@lucide/vue'
import { useAuth } from '@/stores/auth'
import { useApp } from '@/stores/app'
import { time } from '@/utils/format'
import { invalidate } from '@/queries/queryClient'
import { confirmAction, success, fail } from '@/utils/feedback'
import { post } from '@/api/client'
import QueryState from '@/components/common/QueryState.vue'
import LoadingSkeleton from '@/components/common/LoadingSkeleton.vue'
import IcpFooter from '@/components/common/IcpFooter.vue'
import PersonalSettings from '@/views/settings/PersonalSettings.vue'
const auth = useAuth(),
  app = useApp(),
  router = useRouter(),
  route = useRoute()
const narrow = ref(false),
  showSettings = ref(false),
  refreshing = ref(false)
const nav = computed(() => [
  {
    group: '事件分析',
    items: [
      ['event-overview', '态势总览', LayoutDashboard],
      ['event-signals', '信号与阈值', ChartNoAxesCombined],
      ['event-warning', '预警与行动', TriangleAlert],
      ['event-simulation', '链式推演', Route],
      ['event-reports', '解读报告', FileText],
    ] as const,
  },
  {
    group: '管理中心',
    items: [
      ['events', '事件列表', FolderOpen],
      ['data', '数据与任务', Database],
      ['knowledge', '知识卡片', LibraryBig],
      ...(auth.expert ? [['settings', '规则与策略', Settings2] as const] : []),
      ...(auth.admin ? [['users', '账号管理', UsersRound] as const] : []),
    ] as const,
  },
])
// Lazy views resolve before the router commits. Skip the placeholder for a same-frame navigation.
const pending = shallowRef<RouteLocationNormalized>()
let destination: RouteLocationNormalized | undefined
onBeforeRouteUpdate((to, from) => {
  if (to.name === from.name || !to.meta.title) return
  app.menu = false
  destination = to
  requestAnimationFrame(() => {
    if (destination === to) pending.value = to
  })
})
function clearPending() {
  destination = undefined
  pending.value = undefined
}
const stopAfter = router.afterEach((to, _, failure) => {
  // Clicking the current link cancels a pending import without committing another route.
  if (destination === to || !failure || isNavigationFailure(failure, NavigationFailureType.duplicated))
    clearPending()
})
const stopError = router.onError((_, to) => {
  if (destination === to) clearPending()
})
onBeforeUnmount(() => {
  clearPending()
  stopAfter()
  stopError()
})
const page = computed(() => pending.value ?? route)
const eventPage = computed(() => !!page.value.params.eventId)
const waiting = computed(() => !!pending.value || app.loading || (route.name === 'home' && !app.error))
watch(
  () => [route.name, app.loading, app.id, app.error],
  () => {
    if (route.name === 'home' && !app.loading && !app.error)
      void router.replace(app.id ? app.link('event-overview') : '/events')
  },
  { immediate: true },
)
watch(
  () => route.fullPath,
  () => (app.menu = false),
)
function changeEvent(event: Event) {
  const eventId = (event.target as HTMLSelectElement).value
  const name = page.value.name
  if (name === 'data' || name === 'settings') {
    void router.push({ name, query: { event: eventId } })
    return
  }
  void router.push({ name: eventPage.value ? name! : 'event-overview', params: { eventId } })
}
function changeVersion(event: Event) {
  const snapshot = (event.target as HTMLSelectElement).value
  void router.push({ query: { snapshot: snapshot || undefined } })
}
async function activate() {
  const target = app.snapshot!,
    version = app.active?.version || 0
  if (!(await confirmAction('将 v' + target.version + ' 设为所有人默认展示的快照？'))) return
  try {
    await post('/snapshots/' + target.id + '/activate', { expected_version: version })
    await invalidate('snapshots', 'reading')
    await router.replace({ query: {} })
    success('已切换默认快照')
  } catch (e) {
    fail(e)
  }
}
const refreshCycleMs = 800
async function refresh() {
  if (refreshing.value) return
  refreshing.value = true
  // Start the minimum interval on the first frame, in parallel with the requests.
  const firstCycle = new Promise<void>((resolve) => {
    requestAnimationFrame(() => setTimeout(resolve, refreshCycleMs))
  })
  try {
    await invalidate(
      'events',
      'snapshots',
      'reading',
      'datasets',
      'jobs',
      'cards',
      'reports',
      'rules',
      'policies',
      'templates',
      'regions',
      'sources',
      'accounts',
    )
  } finally {
    await firstCycle
    refreshing.value = false
  }
}
async function logout() {
  const revoked = await auth.logout()
  await router.replace('/login')
  if (!revoked) fail(new Error('已清除本地登录信息，无法确认服务器是否已注销'))
}
function openSettings() {
  app.menu = false
  showSettings.value = true
}
</script>
<template>
  <div class="shell" :class="{ narrow, open: app.menu }" @keydown.esc="app.menu = false">
    <a class="skip" href="#workspace">跳至内容</a>
    <button aria-label="关闭导航" class="shade" @click="app.menu = false"></button>
    <aside id="sidebar">
      <div class="side-brand">
        <router-link class="brand" to="/">
          <img src="/favicon.svg" alt="" width="36" height="36" />
          <span>CascDAI</span>
        </router-link>
        <button class="icon mobile" aria-label="收起导航" @click="app.menu = false"><X /></button>
      </div>
      <nav>
        <div v-for="group in nav" :key="group.group">
          <small>{{ group.group }}</small>
          <template v-for="[name, label, icon] in group.items" :key="name">
            <router-link
              v-if="app.id || !name.startsWith('event-')"
              :to="app.link(name)"
              :class="{ selected: name === page.name }"
              :aria-label="label"
              :title="label"
            >
              <component :is="icon" />
              <span>{{ label }}</span>
            </router-link>
          </template>
        </div>
      </nav>
      <div class="side-foot">
        <div class="profile" v-if="auth.me">
          <button class="profile-edit" aria-label="个人设置" title="个人设置" @click="openSettings">
            <b><UserRound /></b>
            <span>
              <strong>{{ auth.me.display_name || auth.me.username }}</strong>
              <small>
                <Settings2 />
                个人设置
              </small>
            </span>
          </button>
          <button class="icon" title="退出登录" aria-label="退出登录" @click="logout"><LogOut /></button>
        </div>
      </div>
    </aside>
    <PersonalSettings v-if="showSettings && auth.me" @closed="showSettings = false" />
    <div class="work">
      <header>
        <button
          class="icon mobile"
          aria-label="打开导航"
          aria-controls="sidebar"
          :aria-expanded="app.menu"
          @click="app.menu = true"
        >
          <Menu />
        </button>
        <button
          class="icon collapse"
          aria-controls="sidebar"
          :aria-expanded="!narrow"
          @click="narrow = !narrow"
          :aria-label="narrow ? '展开导航' : '收起导航'"
        >
          <PanelLeftOpen v-if="narrow" />
          <PanelLeftClose v-else />
        </button>
        <div class="selector" v-if="app.list.length">
          <MapPin />
          <span>{{ app.current?.name || '选择事件' }}</span>
          <ChevronDown />
          <select aria-label="选择事件" :value="app.id" @change="changeEvent">
            <option v-for="item in app.list" :key="item.id" :value="item.id">{{ item.name }}</option>
          </select>
        </div>
        <div class="spacer"></div>
        <div class="selector ver" v-if="app.snapshot">
          <Layers3 />
          <span>快照 v{{ app.snapshot.version }}</span>
          <template v-if="auth.expert">
            <ChevronDown />
            <select aria-label="选择快照" :value="app.selected || ''" @change="changeVersion">
              <option value="">跟随默认快照</option>
              <option v-for="s in app.versions" :key="s.id" :value="s.id">
                v{{ s.version }} · {{ s.summary.is_scenario ? '情景' : s.is_active ? '当前' : '历史' }} ·
                {{ time(s.evaluation_time) }}
              </option>
            </select>
          </template>
        </div>
        <div class="stamp" v-if="app.snapshot">
          <CalendarClock />
          评估时刻
          <strong>{{ time(app.snapshot.evaluation_time) }}</strong>
        </div>
      </header>
      <main id="workspace" :key="page.name">
        <div class="page-heading between" v-if="page.meta.title">
          <div class="row">
            <h1>{{ page.meta.title }}</h1>
            <span class="tag history" v-if="eventPage">
              <History />
              历史复盘
            </span>
          </div>
          <div class="row">
            <small v-if="app.snapshot && eventPage">
              <span class="compact-time">评估 {{ time(app.snapshot.evaluation_time, true) }} ·</span>
              数据截至 {{ time(app.snapshot.data_until) }}
              <span class="zone">· 北京时间</span>
            </small>
            <button
              class="icon"
              aria-label="刷新数据"
              title="刷新数据"
              @click="refresh"
              :aria-busy="refreshing"
              :disabled="refreshing"
            >
              <RefreshCw
                :class="{ spin: refreshing }"
                :style="{ animationDuration: refreshCycleMs + 'ms' }"
              />
            </button>
          </div>
        </div>
        <LoadingSkeleton v-if="waiting" :layout="String(page.name)" full-page />
        <QueryState v-else :error="app.error" :stale="!!app.snapshot" @retry="app.reload" />
        <template v-if="!waiting && (!app.error || app.snapshot)">
          <section v-if="eventPage && !app.current" class="empty panel">
            事件不存在
            <router-link to="/events" class="btn">返回事件列表</router-link>
          </section>
          <div class="panel empty" v-else-if="app.selected && !app.snapshot">
            此快照不可用
            <button class="btn" @click="router.replace({ query: {} })">返回默认版本</button>
          </div>
          <section
            v-else-if="eventPage && !app.snapshot && route.name !== 'event-reports'"
            class="empty panel"
          >
            <Layers3 />
            此事件尚无成功快照
            <router-link class="btn" to="/data">查看数据与任务</router-link>
          </section>
          <template v-else>
            <div class="notice wrap" v-if="app.snapshot && !app.snapshot.is_active">
              <History />
              {{ app.snapshot.summary.is_scenario ? '情景推演，不能用于预报' : '正在查看历史快照' }} v{{
                app.snapshot.version
              }}
              <button class="btn" v-if="app.active" @click="router.replace({ query: {} })">
                回到当前版本
              </button>
              <button
                v-if="auth.expert && !app.snapshot.summary.is_scenario"
                class="btn"
                @click="activate"
              >
                设为默认
              </button>
            </div>
            <router-view :key="[app.id, app.snapshot?.id].join('/')" />
          </template>
        </template>
      </main>
      <IcpFooter />
    </div>
  </div>
</template>
