import axios, { type AxiosError } from 'axios'
interface Tokens {
  access: string
  refresh: string
}
const key = 'casc-session'
export function session(): Tokens | null {
  return JSON.parse(sessionStorage.getItem(key) || 'null')
}
// Rotation preserves the generation. A login or logout invalidates pending retries.
let generation = 0
const owners = new WeakMap<object, number>()
export function save(tokens: Tokens | null) {
  generation++
  refreshing = undefined
  if (tokens) sessionStorage.setItem(key, JSON.stringify(tokens))
  else sessionStorage.removeItem(key)
}
const api = axios.create({ baseURL: '/api/v1', timeout: Number(import.meta.env.VITE_API_TIMEOUT_MS) })
api.interceptors.request.use((c) => {
  owners.set(c, generation)
  const access = session()?.access
  if (access && !c.url?.startsWith('/auth/')) c.headers.Authorization = 'Bearer ' + access
  return c
})
let refreshing: Promise<void> | undefined
function revoke(refresh: string) {
  return api.post('/auth/logout', { refresh }, { timeout: 5000 })
}
export async function endSession() {
  const previous = session()
  const pending = refreshing
  save(null)
  if (!previous) return
  // If a rotation finishes after logout, refresh() revokes its new token itself.
  if (pending) {
    try {
      await pending
      return
    } catch {
      // The original refresh may still be usable.
    }
  }
  await revoke(previous.refresh)
}
async function refresh(previous: Tokens, owner: number) {
  try {
    const { data } = await api.post<Tokens>('/auth/refresh', { refresh: previous.refresh })
    if (generation === owner) sessionStorage.setItem(key, JSON.stringify(data))
    else await revoke(data.refresh)
  } catch (error) {
    if (generation === owner) {
      save(null)
      window.dispatchEvent(new Event('session-expired'))
    }
    throw error
  } finally {
    if (generation === owner) refreshing = undefined
  }
}
function fieldErrors(value: unknown): string[] {
  if (typeof value === 'string') return [value]
  if (value && typeof value === 'object') return Object.values(value).flatMap(fieldErrors)
  return []
}
api.interceptors.response.use(
  (r) => r,
  async (e: AxiosError<{ message: string; trace_id: string; detail?: Record<string, unknown> }>) => {
    const c = e.config,
      tokens = session(),
      status = e.response?.status,
      d = e.response?.data
    const owner = generation
    if (
      status === 401 &&
      c &&
      owners.get(c) === owner &&
      tokens &&
      !c.url?.startsWith('/auth/') &&
      !c.headers['X-Session-Retry']
    ) {
      c.headers['X-Session-Retry'] = '1'
      if (c.headers.Authorization === 'Bearer ' + tokens.access)
        await (refreshing ??= refresh(tokens, owner))
      if (generation === owner && session()) return api.request(c)
    }
    const reason =
      d?.message === '请求参数有误' && d.detail ? fieldErrors(d.detail).join(' ') : d?.message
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
