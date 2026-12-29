import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { get, post, save, session } from '@/api/client'
import { client } from '@/queries/queryClient'
import type { Account } from '@/types/models'
export const useAuth = defineStore('auth', () => {
  const me = ref<Account>()
  const admin = computed(() => me.value?.role === 'admin')
  const expert = computed(() => admin.value || me.value?.role === 'expert')
  function logout() {
    me.value = undefined
    save(null)
    client.clear()
    sessionStorage.removeItem('event')
  }
  async function identify() {
    if (!me.value && session()) me.value = await get<Account>('/users/me')
    return me.value
  }
  async function login(username: string, password: string) {
    logout()
    save(await post('/auth/login', { username, password }))
    try {
      await identify()
    } catch (e) {
      logout()
      throw e
    }
  }
  return { me, expert, admin, login, identify, logout }
})
