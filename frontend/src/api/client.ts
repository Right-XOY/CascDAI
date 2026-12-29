import axios, { type AxiosError } from 'axios'
interface Tokens {
  access: string
  refresh: string
}
const key = 'casc-session'
export function session(): Tokens | null {
  return JSON.parse(sessionStorage.getItem(key) || 'null')
}
export function save(tokens: Tokens | null) {
  if (tokens) sessionStorage.setItem(key, JSON.stringify(tokens))
  else sessionStorage.removeItem(key)
}
const api = axios.create({ baseURL: '/api/v1', timeout: 30000 })
api.interceptors.request.use((c) => {
  const access = session()?.access
  if (access && !c.url?.startsWith('/auth/')) c.headers.Authorization = 'Bearer ' + access
  return c
})
let refreshing: Promise<void> | undefined
async function refresh(previous: Tokens) {
  try {
    const { data } = await api.post<{ access: string }>('/auth/refresh', { refresh: previous.refresh })
    if (session()?.refresh === previous.refresh) save({ ...previous, access: data.access })
  } catch (error) {
    if (session()?.refresh === previous.refresh) {
      save(null)
      window.dispatchEvent(new Event('session-expired'))
    }
    throw error
  } finally {
    refreshing = undefined
  }
}
api.interceptors.response.use(
  (r) => r,
  async (e: AxiosError<{ message: string; trace_id: string; detail?: Record<string, unknown> }>) => {
    const c = e.config,
      tokens = session(),
      status = e.response?.status,
      d = e.response?.data
    if (status === 401 && c && tokens && !c.url?.startsWith('/auth/') && !c.headers['X-Session-Retry']) {
      c.headers['X-Session-Retry'] = '1'
      if (c.headers.Authorization === 'Bearer ' + tokens.access) await (refreshing ??= refresh(tokens))
      if (session()?.refresh === tokens.refresh) return api.request(c)
    }
    const reason =
      d?.message === '请求参数有误' && d.detail ? Object.values(d.detail).flat().join(' ') : d?.message
    const message =
      status === 401
        ? '账号或密码有误，或登录已过期'
        : status === 403
          ? '当前账号无此权限'
          : status === 429
            ? '请求过于频繁，请稍后重试'
            : status === 409 && d?.message?.includes('expected_version')
              ? '版本已更新，请刷新后重试'
              : status === 404
                ? '找不到对应记录或文件'
                : !status || status === 502
                  ? '无法连接服务，请检查网络和后端状态'
                  : reason || '请求失败，请稍后重试'
    throw Object.assign(new Error(message), { status, traceId: d?.trace_id })
  },
)
export const get = async <T>(url: string, params?: object, signal?: AbortSignal) =>
  (await api.get<T>(url, { params, signal })).data
export const post = async <T>(url: string, data: object = {}, task = false) =>
  (
    await api.post<T>(
      url,
      data,
      task ? { timeout: 0, headers: { 'Idempotency-Key': crypto.randomUUID() } } : {},
    )
  ).data
export const patch = async <T>(url: string, data: object, version: number) =>
  (await api.patch<T>(url, data, { headers: { 'If-Match': String(version) } })).data
export const archive = async (url: string, version: number) =>
  api.delete(url, { headers: { 'If-Match': String(version) } })
export async function blob(path: string, signal?: AbortSignal) {
  const u = new URL(path, window.location.origin)
  if (u.origin !== location.origin || !/^\/(media|api\/v1)\//.test(u.pathname))
    throw new Error('无效的文件地址')
  return (await api.get<Blob>(u.pathname, { baseURL: '', responseType: 'blob', signal })).data
}
export interface Page<T> {
  count: number
  results: T[]
  next: string | null
}
export async function all<T>(url: string, params?: object, signal?: AbortSignal) {
  const rows: T[] = []
  for (let page = 1; ; page++) {
    const data = await get<Page<T>>(url, { ...params, page, page_size: 100 }, signal)
    rows.push(...data.results)
    if (!data.next) return rows
  }
}
