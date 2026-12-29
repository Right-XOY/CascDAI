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
  LoaderCircle,
  CirclePlay,
  CircleAlert,
} from '@lucide/vue'
import { useAuth } from '@/stores/auth'
import IcpFooter from '@/components/common/IcpFooter.vue'

const auth = useAuth(),
  route = useRoute(),
  router = useRouter()
const username = ref(localStorage.getItem('casc-username') || ''),
  password = ref(''),
  remember = ref(!!username.value)
const show = ref(false),
  capsLock = ref(false),
  busy = ref<'account' | 'demo' | null>(null),
  error = ref('')
const localDemo = import.meta.env.DEV && ['127.0.0.1', 'localhost'].includes(location.hostname)

function checkCaps(event: KeyboardEvent) {
  capsLock.value = event.getModifierState('CapsLock')
}

async function login(demo = false) {
  if (busy.value) return
  busy.value = demo && localDemo ? 'demo' : 'account'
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
    busy.value = null
  }
}
</script>

<template>
  <main class="login">
    <img class="valley" src="/valley.webp" alt="" fetchpriority="high" />
    <section class="scene">
      <h1>灾害链分析与推演平台</h1>
      <p lang="en">Cascading Disaster Analysis &amp; Intelligence</p>
      <div class="location row">
        <MapPin />
        西藏 · 吉隆流域
        <span>28.29° N &nbsp; 85.53° E</span>
      </div>
    </section>
    <form class="access" aria-labelledby="login-heading" @submit.prevent="login()">
      <div class="masthead">
        <svg class="contours" viewBox="0 0 250 150" fill="none" aria-hidden="true">
          <path
            v-for="i in 27"
            :key="i"
            d="M-80 8C-12 28 31 103 85 69S115 5 175 20 245 88 316 37"
            :transform="`translate(${i * 5 - 46} ${i * 5 - 94})`"
          />
        </svg>
        <div class="brand">
          <img width="38" height="38" src="/favicon.svg" alt="" />
          CascDAI
        </div>
        <h2 id="login-heading">账号登录</h2>
        <p>请使用分配的账号进入历史复盘工作台</p>
      </div>
      <label for="login-username">用户名</label>
      <div class="field">
        <UserRound />
        <input
          id="login-username"
          name="username"
          autocomplete="username"
          v-model="username"
          placeholder="请输入用户名"
          maxlength="150"
          autocapitalize="none"
          spellcheck="false"
          required
          :readonly="!!busy"
          @input="error = ''"
        />
      </div>
      <div class="password-label between">
        <label for="login-password">密码</label>
        <small role="status" v-if="capsLock">大写锁定已开启</small>
      </div>
      <div class="field">
        <LockKeyhole />
        <input
          id="login-password"
          name="password"
          v-model="password"
          autocomplete="current-password"
          :type="show ? 'text' : 'password'"
          placeholder="请输入密码"
          required
          :readonly="!!busy"
          @keydown="checkCaps"
          @keyup="checkCaps"
          @blur="capsLock = false"
          @input="error = ''"
        />
        <button
          type="button"
          class="icon"
          :aria-label="show ? '隐藏密码' : '显示密码'"
          aria-controls="login-password"
          @mousedown.prevent
          @click="show = !show"
        >
          <EyeOff v-if="show" />
          <Eye v-else />
        </button>
      </div>
      <label class="row remember">
        <input type="checkbox" v-model="remember" :disabled="!!busy" />
        记住用户名
      </label>
      <p v-if="error" role="alert" class="error row">
        <CircleAlert />
        {{ error }}
      </p>
      <button type="submit" class="btn primary ts-button" :disabled="!!busy">
        {{ busy === 'account' ? '登录中…' : '登录工作台' }}
        <LoaderCircle v-if="busy === 'account'" class="spin" />
        <ArrowRight v-else />
      </button>
      <button v-if="localDemo" type="button" class="btn demo" :disabled="!!busy" @click="login(true)">
        <LoaderCircle v-if="busy === 'demo'" class="spin" />
        <CirclePlay v-else />
        {{ busy === 'demo' ? '正在进入演示…' : '使用一线演示账号' }}
      </button>
    </form>
    <IcpFooter />
  </main>
</template>

<style scoped lang="scss">
.login {
  --inset: clamp(36px, 7vw, 142px);
  display: grid;
  grid-template-columns: minmax(0, 1fr) clamp(404px, 33vw, 480px);
  grid-template-rows: 1fr auto;
  column-gap: 4vw;
  align-items: center;
  min-height: 100svh;
  position: relative;
  isolation: isolate;
  background: #0b3633;
  padding: 54px var(--inset) 0;
  &::before {
    content: '';
    position: absolute;
    inset: 0;
    z-index: -1;
    background:
      linear-gradient(0deg, #052d2ceb, #082f2d77 29%, transparent 59%),
      radial-gradient(ellipse at 16% 83%, #022c29ab, transparent 46%);
  }
}
.valley {
  position: absolute;
  inset: 0;
  z-index: -2;
  width: 100%;
  height: 100%;
  object-fit: cover;
  object-position: 62% 14%;
  transform: scaleX(-1);
}
.scene {
  align-self: end;
  margin-bottom: clamp(62px, 10vh, 140px);
  color: white;
  text-shadow: 0 2px 14px #042b2859;
  h1 {
    font-size: clamp(30px, 3.85vw, 70px);
    letter-spacing: 0.02em;
    line-height: 1.3;
  }
  p {
    font-size: clamp(14px, 1.26vw, 22px);
    letter-spacing: 0.045em;
    margin-top: 9px;
    font-weight: 500;
  }
}
.location {
  margin-top: 30px;
  color: #effbf7;
  font-weight: 550;
  gap: 8px;
  svg {
    color: #ffc387;
  }
  span {
    margin-left: 8px;
    padding-left: 16px;
    border-left: 1px solid #ffffff6e;
    color: #deefea;
    letter-spacing: 0.05em;
    font-size: 13px;
  }
}
.access {
  --pad: clamp(34px, 3.2vw, 50px);
  padding: var(--pad);
  color: #123931;
  background: #fcfefc;
  box-shadow:
    0 24px 72px #072d2a33,
    0 3px 10px #072d2a0a;
  border-radius: 24px;
  min-width: 0;
  margin-block: 22px;
  label {
    font-weight: 600;
  }
  .remember {
    width: fit-content;
    margin: 10px 0 16px;
    min-height: 34px;
    font-size: 13px;
    font-weight: 500;
    color: #415b55;
    cursor: pointer;
  }
  .error {
    margin-bottom: 16px;
  }
}
.masthead {
  position: relative;
  isolation: isolate;
  margin-bottom: 29px;
  .brand {
    color: #0c493e;
    font-size: 26px;
  }
  h2 {
    font-size: 30px;
    margin: 28px 0 5px;
  }
  p {
    color: #576c67;
  }
}
.contours {
  position: absolute;
  z-index: -1;
  pointer-events: none;
  top: calc(-1 * var(--pad));
  right: calc(-1 * var(--pad));
  width: 73%;
  stroke: #449681;
  stroke-width: 0.95;
  opacity: 0.24;
  border-top-right-radius: 24px;
  mask-image: radial-gradient(ellipse at right top, black 15%, transparent 73%);
}
.password-label {
  margin-top: 20px;
  small {
    color: #9b450e;
  }
}
.field {
  display: flex;
  align-items: center;
  gap: 12px;
  background: white;
  margin-top: 8px;
  padding: 0 6px 0 15px;
  border: 1px solid #c7d6d2;
  border-radius: 10px;
  color: #617872;
  transition:
    border-color 0.16s,
    box-shadow 0.16s,
    color 0.16s;
  &:hover {
    border-color: #88afa5;
  }
  &:focus-within {
    border-color: var(--primary);
    color: var(--primary);
    box-shadow: 0 0 0 3px #13816c20;
  }
  input {
    border: 0;
    padding: 0;
    flex: 1;
    min-width: 0;
    height: 50px;
    outline: none;
    font-weight: 400;
    color: var(--ink);
    &::placeholder {
      color: #60756f;
    }
  }
  .icon {
    width: 40px;
    min-height: 40px;
  }
}
.access .btn {
  width: 100%;
  min-height: 50px;
  font-size: 15px;
  gap: 10px;
  border-radius: 10px;
  svg {
    width: 18px;
    height: 18px;
  }
}
.ts-button {
  box-shadow:
    inset 0 1px #ffffff35,
    inset 0 -2px #063c3329,
    0 3px 6px #053b301a;
  &:focus-visible {
    outline-offset: 4px;
  }
}
.access .demo {
  margin-top: 12px;
  color: var(--primary);
  font-size: 14px;
  border-color: #c2d9d2;
  background: transparent;
  &:hover:not(:disabled) {
    background: var(--tint);
    border-color: #8abcb0;
  }
}
.icp {
  grid-column: 1 / -1;
  justify-self: end;
  margin-right: calc(-1 * var(--inset));
  color: #e6f2ee;
}
@media (hover: hover) and (prefers-reduced-motion: no-preference) {
  .ts-button .lucide-arrow-right {
    transition: transform 0.2s ease;
  }
  .ts-button:hover .lucide-arrow-right {
    transform: translateX(4px);
  }
}
@media (min-width: 861px) and (max-height: 780px) {
  .login {
    padding-top: 38px;
  }
  .access {
    --pad: 32px;
    margin-block: 16px;
  }
  .masthead {
    margin-bottom: 22px;
    h2 {
      margin-top: 20px;
    }
  }
}
@media (max-width: 1080px) {
  .login {
    --inset: 4.5vw;
    grid-template-columns: minmax(0, 1fr) 390px;
  }
  .scene h1 {
    font-size: 3.95vw;
  }
}
@media (max-width: 860px) {
  .login {
    --inset: clamp(14px, 4.5vw, 40px);
    --sky: clamp(144px, min(24svh, 56vw), 320px);
    grid-template-columns: minmax(0, 1fr);
    grid-template-rows: auto auto 1fr;
    padding-top: 0;
    justify-items: center;
    align-items: end;
    &::before {
      background: linear-gradient(
        180deg,
        transparent calc(var(--sky) - min(19vw, 144px)),
        #042d2bad calc(var(--sky) + 6px),
        #0638318f calc(var(--sky) + 120px),
        #073430 100%
      );
    }
  }
  .valley {
    transform: none;
    height: min(100%, 108vw);
    object-position: 73% 30%;
    mask-image: linear-gradient(black 75%, transparent);
  }
  .scene {
    margin: var(--sky) 0 24px;
    text-align: center;
    h1 {
      font-size: clamp(23px, 6vw, 36px);
    }
    p {
      margin-top: 4px;
      font-size: clamp(12px, 2.8vw, 16px);
    }
    .location {
      display: none;
    }
  }
  .access {
    width: min(100%, 440px);
    --pad: clamp(22px, 6.5vw, 38px);
    margin: 0 0 18px;
    border-radius: 20px;
  }
  .masthead {
    position: static;
    margin-bottom: 22px;
    .brand {
      position: absolute;
      left: var(--inset);
      top: 21px;
      font-size: 22px;
      gap: 8px;
      img {
        width: 32px;
        height: 32px;
      }
    }
    h2 {
      font-size: 25px;
      margin-top: 0;
    }
    p {
      font-size: 13px;
    }
  }
  .contours {
    display: none;
  }
  .field input {
    font-size: 16px;
  }
}
@media (max-height: 780px) and (max-width: 860px) {
  .login {
    --sky: clamp(110px, calc(100svh - 548px), 176px);
  }
  .scene {
    margin-bottom: 18px;
  }
  .access {
    --pad: 22px;
    margin-bottom: 4px;
    .btn {
      min-height: 46px;
    }
  }
  .masthead {
    margin-bottom: 16px;
  }
  .field input {
    height: 44px;
  }
  .password-label {
    margin-top: 14px;
  }
  .access .remember {
    margin-block: 5px 10px;
  }
}
@media (max-height: 700px) and (max-width: 860px) {
  .scene p {
    display: none;
  }
}
@media (max-height: 540px) and (560px <= width <= 860px) {
  .login {
    gap: 0 12px;
    grid-template-columns: minmax(0, 1fr) minmax(290px, 48%);
    grid-template-rows: 1fr auto;
    padding-top: 12px;
    align-items: center;
    &::before {
      background: linear-gradient(0deg, #052d2cf5, #052d2c77 46%, transparent 76%);
    }
  }
  .scene {
    align-self: end;
    justify-self: start;
    margin-bottom: 58px;
    text-align: left;
    h1 {
      font-size: 3.6vw;
      text-wrap: balance;
    }
  }
  .valley {
    object-position: 68% 45%;
  }
  .access {
    --pad: 18px;
    margin-block: 0;
  }
  .masthead {
    margin-bottom: 10px;
    p {
      display: none;
    }
  }
  .field {
    margin-top: 4px;
  }
}
</style>
