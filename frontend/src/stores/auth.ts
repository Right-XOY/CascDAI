import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { endSession, get, post, save, session } from '@/api/client'
import { client } from '@/queries/queryClient'
import type { Account } from '@/types/models'
export const useAuth = defineStore('auth', () => {
  const me = ref<Account>()
  const admin = computed(() => me.value?.role === 'admin')
  const expert = computed(() => admin.value || me.value?.role === 'expert')
  async function logout() {
    me.value = undefined
    client.clear()
    sessionStorage.removeItem('event')
    try {
      await endSession()
      return true
    } catch {
      return false
    }
  }
  async function identify() {
    if (!me.value && session()) me.value = await get<Account>('/users/me')
    return me.value
  }
  async function login(username: string, password: string) {
    await logout()
    save(await post('/auth/login', { username, password }))
    try {
      await identify()
    } catch (e) {
      await logout()
      throw e
    }
  }
  return { me, expert, admin, login, identify, logout }
})
