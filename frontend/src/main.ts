import { createApp, nextTick } from 'vue'
import { createPinia } from 'pinia'
import { VueQueryPlugin } from '@tanstack/vue-query'
import { client } from './queries/queryClient'
import router from './router'
import App from './App.vue'
import { finishOpening } from './opening'
import '@fontsource-variable/manrope/index.css'
import 'element-plus/theme-chalk/base.css'
import 'element-plus/theme-chalk/el-overlay.css'
import 'element-plus/theme-chalk/el-drawer.css'
import 'element-plus/theme-chalk/el-dialog.css'
import 'element-plus/theme-chalk/el-message.css'
import 'element-plus/theme-chalk/el-message-box.css'
import 'element-plus/theme-chalk/el-button.css'
import 'element-plus/theme-chalk/el-input.css'
import 'element-plus/theme-chalk/el-icon.css'
import 'element-plus/theme-chalk/el-popper.css'
import 'element-plus/theme-chalk/el-tooltip.css'
import './styles/index.scss'
createApp(App).use(createPinia()).use(VueQueryPlugin, { queryClient: client }).use(router).mount('#app')
void router.isReady().then(
  () => nextTick(finishOpening),
  () => document.getElementById('opening')?.remove(),
)
