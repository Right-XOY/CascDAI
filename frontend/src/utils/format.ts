const clock = new Intl.DateTimeFormat('sv-SE', {
  timeZone: 'Asia/Shanghai',
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
  hour: '2-digit',
  minute: '2-digit',
  hourCycle: 'h23',
})
export const time = (iso?: string | null, short = false) =>
  iso ? clock.format(new Date(iso)).slice(short ? 5 : 0) : '—'
export const num = (value?: number | null, places = 2) =>
  value == null
    ? '—'
    : Number(value.toFixed(Math.abs(value) < 1 && places === 2 ? 4 : places)).toString()
export const pct = (ratio?: number | null) => (ratio == null ? '—' : (ratio * 100).toFixed(1) + '%')
export const range = (a?: string | null, b?: string | null) =>
  a && b ? time(a, true) + ' 至 ' + time(b, true) : '未开启'
export const period = (s: string) =>
  s === 'static' ? '静态值' : '近 ' + s.replace('d', ' 天').replace('h', ' 小时')
export const roles = { field_officer: '一线人员', expert: '专家', admin: '管理员' }
export const stages = { normal: '正常', watch: '关注', alert: '警戒', critical: '紧急' }
export const tracks: Record<string, string> = { conservative: '保守轨', fluidized: '流态化轨' }
export const jobNames: Record<string, string> = {
  llm_report: '解读报告',
  report_export: '报告导出',
  ingest: '数据接入',
  analysis: '离线分析',
  simulation: '重仿真',
}
export const jobStatus = {
  queued: '排队中',
  running: '运行中',
  failed: '失败',
  cancelled: '已取消',
  succeeded: '已完成',
}
export const params = { mu: '高固相摩擦参数', xi: '湍流系数', E_s: '床料卷入率', E_w: '河道掺水率' }
export const categories: Record<string, string> = {
  metric_glossary: '术语释义',
  threshold_rationale: '阈值依据',
  action_plan: '行动预案',
  historical_case: '历史案例',
}
export const branches: Record<string, string> = {
  hard: '沟谷硬触发',
  rain: '降雨触发',
  melt: '融水触发',
  watch_src: '源区关注',
}
