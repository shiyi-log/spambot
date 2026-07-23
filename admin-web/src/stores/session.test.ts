import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const { get, post, setCsrfToken } = vi.hoisted(() => ({
  get: vi.fn(),
  post: vi.fn(),
  setCsrfToken: vi.fn(),
}))
vi.mock('../api/client', () => ({ api: { get, post }, setCsrfToken }))

import { useSessionStore } from './session'

describe('session store', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    get.mockReset()
    post.mockReset()
    setCsrfToken.mockReset()
  })

  it('logs in and stores the CSRF token', async () => {
    post.mockResolvedValueOnce({ data: { user: { id: 1, username: 'admin', role: 'admin' }, csrfToken: 'csrf' } })
    const store = useSessionStore()
    await store.login('admin', 'password')
    expect(store.user?.username).toBe('admin')
    expect(setCsrfToken).toHaveBeenCalledWith('csrf')
  })

  it('clears failed restore and logout state', async () => {
    get.mockRejectedValueOnce(new Error('unauthorized'))
    post.mockResolvedValueOnce({ data: { ok: true } })
    const store = useSessionStore()
    await store.restore()
    expect(store.user).toBeNull()
    await store.logout()
    expect(setCsrfToken).toHaveBeenCalledWith('')
  })

  it('refreshes the CSRF token when restoring a cookie session', async () => {
    get.mockResolvedValueOnce({ data: { id: 1, username: 'admin', role: 'admin' } })
    post.mockResolvedValueOnce({ data: { csrfToken: 'refreshed' } })
    const store = useSessionStore()
    await store.restore()
    expect(store.user?.username).toBe('admin')
    expect(post).toHaveBeenCalledWith('/auth/csrf')
    expect(setCsrfToken).toHaveBeenCalledWith('refreshed')
  })
})
