import axios from 'axios'

export const api = axios.create({ baseURL: '/api/admin/v1', withCredentials: true })
let csrfToken = sessionStorage.getItem('csrfToken') ?? ''
let csrfRefresh: Promise<string> | null = null

export function setCsrfToken(value: string) {
  csrfToken = value
  sessionStorage.setItem('csrfToken', value)
}

api.interceptors.request.use((config) => {
  if (csrfToken && config.method !== 'get') config.headers['X-CSRF-Token'] = csrfToken
  return config
})

api.interceptors.response.use(undefined, async (error) => {
  const original = error.config as (typeof error.config & { _csrfRetried?: boolean }) | undefined
  const invalidCsrf = error.response?.status === 403 && error.response?.data?.detail === 'invalid csrf token'
  if (!invalidCsrf || !original || original._csrfRetried || original.url?.endsWith('/auth/csrf')) throw error
  original._csrfRetried = true
  csrfRefresh ??= api.post('/auth/csrf').then((response) => {
    const token = response.data.csrfToken as string
    setCsrfToken(token)
    return token
  }).finally(() => { csrfRefresh = null })
  const token = await csrfRefresh
  original.headers['X-CSRF-Token'] = token
  return api.request(original)
})

export type Admin = { id: number; username: string; role: 'viewer' | 'operator' | 'admin' }
export type ContentItem = {
  key: string
  kind: 'message' | 'button'
  text: string
  attachmentPath: string | null
  referenceText: string
  evidenceLevel: string
  stateScope: string | null
  transitionKey: string | null
  draftText: string
  draftAttachmentPath: string | null
  draftRevision: number | null
  draftBaseVersion: number
}
export type ContentResponse = {
  version: number
  items: ContentItem[]
  keyboards: Record<string, string[][]>
}
