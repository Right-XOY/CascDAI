<script setup lang="ts">
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  ArrowRight,
  Eye,
  EyeOff,
  UserRound,
  LockKeyhole,
  MapPin,
  ShieldCheck,
  LoaderCircle,
} from '@lucide/vue'
import { useAuth } from '@/stores/auth'
const auth = useAuth(),
  route = useRoute(),
  router = useRouter()
const username = ref(localStorage.getItem('casc-username') || ''),
  password = ref(''),
  remember = ref(!!username.value)
const show = ref(false),
  busy = ref(false),
  error = ref('')
const localDemo = import.meta.env.DEV && ['127.0.0.1', 'localhost'].includes(location.hostname)
async function login(demo = false) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    if (demo && localDemo) await auth.login('officer', 'dev-officer-pass')
    else {
      await auth.login(username.value.trim(), password.value)
      if (remember.value) localStorage.setItem('casc-username', username.value.trim())
      else localStorage.removeItem('casc-username')
    }
    const next = route.query.next
    await router.replace(typeof next === 'string' && /^\/(?!\/)/.test(next) ? next : '/')
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    busy.value = false
  }
}
</script>
<template>
  <main class="login">
    <section class="scene">
      <div class="brand">
        <img width="42" height="42" src="/favicon.svg" alt="" />
        CascDAI
      </div>
      <div class="caption">
        <div class="row">
          <MapPin :size="17" />
          西藏 · 吉隆流域
          <span>28.29° N &nbsp; 85.53° E</span>
        </div>
        <h1>灾害链分析与推演平台</h1>
        <p>Cascading Disaster Analysis &amp; Intelligence</p>
      </div>
    </section>
    <section class="access">
      <form class="stack" @submit.prevent="login()">
        <div class="eyebrow">CascDAI &nbsp; / &nbsp; 历史复盘</div>
        <h2>账号登录</h2>
        <p class="muted">请使用分配的账号进入工作台</p>
        <label>
          用户名
          <div class="field">
            <UserRound />
            <input
              autocomplete="username"
              v-model="username"
              placeholder="请输入用户名"
              required
              maxlength="150"
            />
          </div>
        </label>
        <label>
          密码
          <div class="field">
            <LockKeyhole />
            <input
              v-model="password"
              autocomplete="current-password"
              :type="show ? 'text' : 'password'"
              placeholder="请输入密码"
              required
            />
            <button
              type="button"
              class="icon"
              :aria-label="show ? '隐藏密码' : '显示密码'"
              @click="show = !show"
            >
              <EyeOff v-if="show" />
              <Eye v-else />
            </button>
          </div>
        </label>
        <label class="row remember">
          <input type="checkbox" v-model="remember" />
          记住用户名
        </label>
        <p v-if="error" role="alert" class="error">{{ error }}</p>
        <button class="btn primary" :disabled="busy">
          {{ busy ? '登录中…' : '登录工作台' }}
          <LoaderCircle v-if="busy" class="spin" />
          <ArrowRight v-else />
        </button>
        <button type="button" class="btn" v-if="localDemo" :disabled="busy" @click="login(true)">
          使用一线演示账号
        </button>
      </form>
      <footer class="row">
        <ShieldCheck />
        仅用于历史复盘研究，不能用于实时预警
      </footer>
    </section>
  </main>
</template>
<style scoped lang="scss">
.login {
  display: grid;
  grid-template-columns: 55% 45%;
  min-height: 100dvh;
  background: white;
}
.scene {
  background:
    linear-gradient(0deg, #042d28dc, transparent 38%),
    url(/valley.webp) 95% center/cover;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  padding: clamp(32px, 5vw, 90px);
  color: white;
}
.brand {
  color: #0c3b34;
  font-size: 29px;
}
.caption {
  .row {
    font-size: 14px;
    letter-spacing: 1px;
  }
  span {
    font-size: 12px;
    opacity: 0.82;
    border-left: 1px solid #ffffff70;
    padding-left: 14px;
    margin-left: 4px;
  }
  h1 {
    font-size: clamp(30px, 3.2vw, 54px);
    letter-spacing: 0.05em;
    margin: 12px 0 6px;
  }
  p {
    font-size: clamp(14px, 1.22vw, 22px);
    letter-spacing: 0.045em;
  }
}
.access {
  display: grid;
  place-items: center;
  position: relative;
  padding: 78px 34px 100px;
}
form {
  width: min(100%, 382px);
  gap: 20px;
  h2 {
    font-size: 32px;
    margin-top: -12px;
  }
  p.muted {
    margin: -15px 0 14px;
    font-size: 15px;
  }
  label {
    font-weight: 600;
  }
  button.btn {
    min-height: 50px;
    font-size: 15px;
    border-radius: 9px;
  }
  .btn + .btn {
    margin-top: -8px;
  }
  .remember {
    font-size: 13px;
    color: var(--muted);
    font-weight: 400;
    margin: -2px 0 6px;
  }
}
.eyebrow {
  font-weight: 750;
  letter-spacing: 0.13em;
  color: var(--primary);
  font-size: 12px;
}
.field {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: 8px;
  padding: 0 12px 0 16px;
  border: 1px solid #cdd9d6;
  border-radius: 9px;
  color: var(--muted);
  &:focus-within {
    border-color: var(--primary);
    box-shadow: 0 0 0 3px var(--tint);
  }
  input {
    border: 0;
    padding: 0;
    flex: 1;
    height: 50px;
    outline: none;
    font-weight: 400;
  }
  .icon {
    margin-right: -6px;
  }
}
footer {
  font-size: 13px;
  color: var(--muted);
  position: absolute;
  bottom: 32px;
  svg {
    width: 16px;
  }
}
@media (max-width: 800px) {
  .login {
    display: flex;
    flex-direction: column;
  }
  .scene {
    min-height: 190px;
    background-position: 50% 44%;
    padding: 22px 7%;
  }
  .brand {
    font-size: 23px;
    color: white;
    text-shadow: 0 1px 3px #113e3d;
    img {
      width: 32px;
      height: 32px;
    }
  }
  .caption {
    .row,
    p {
      display: none;
    }
    h1 {
      font-size: 23px;
      margin: 0;
    }
  }
  .access {
    flex: 1;
    padding: 36px 7% 86px;
  }
  .eyebrow {
    display: none;
  }
  form {
    gap: 17px;
    h2 {
      font-size: 26px;
      margin: 0;
    }
    p.muted {
      margin: -10px 0 4px;
    }
  }
  footer {
    bottom: 24px;
  }
}
</style>
