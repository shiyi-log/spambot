import { defineStore } from 'pinia'
import { ref } from 'vue'
import { api, type Admin, setCsrfToken } from '../api/client'

export const useSessionStore = defineStore('session', () => {
  const user = ref<Admin | null>(null)
  async function restore() {
    try {
      user.value = (await api.get<Admin>('/auth/me')).data
      setCsrfToken((await api.post('/auth/csrf')).data.csrfToken)
    } catch { setCsrfToken(''); user.value = null }
  }
  async function login(username: string, password: string) {
    const { data } = await api.post('/auth/login', { username, password })
    setCsrfToken(data.csrfToken)
    user.value = data.user
  }
  async function logout() {
    await api.post('/auth/logout')
    setCsrfToken('')
    user.value = null
  }
  return { user, restore, login, logout }
})
