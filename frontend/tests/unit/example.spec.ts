import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import ThresholdRuler from '@/components/common/ThresholdRuler.vue'
import ActionTimeline from '@/components/common/ActionTimeline.vue'
import ScenarioPanel from '@/views/simulation/ScenarioPanel.vue'
import { time } from '@/utils/format'
import type { Signal, ActionWindow } from '@/types/models'
describe('历史复盘', () => {
  it('统一使用北京时间，区间不会随本地时区变化', () => {
    expect(time('2026-08-26T01:00:00Z')).toBe('2026-08-26 09:00')
  })
  it('风险方向递减时按后端分档定位', () => {
    const signal = {
      direction: 'lower_worse',
      current_value: -3,
      state: 'alert',
      state_label: '警戒',
      unit: '℃',
      bands: [
        { state: 'normal', value: null },
        { state: 'watch', value: 2 },
        { state: 'alert', value: -2 },
        { state: 'critical', value: -4 },
      ],
    } as Signal
    const w = mount(ThresholdRuler, { props: { signal, compact: true } })
    expect(w.get('i').attributes('style')).toContain('62.5%')
    expect(w.get('[role=img]').attributes('aria-label')).toContain('警戒')
  })
  it('选择未开启的窗口仍能查阅预案', async () => {
    const w = mount(ActionTimeline, {
      props: {
        items: [{ code: 'L3', label: '紧急', active: false, start: null, end: null } as ActionWindow],
        selected: 'L2',
        evaluation: '2026-08-26T09:00:00+08:00',
        eventTime: '2026-08-26T10:30:00+08:00',
      },
    })
    expect(w.text()).toContain('未开启')
    await w.get('button').trigger('click')
    expect(w.emitted('choose')).toEqual([['L3']])
  })
  it('一线账号仅按快照提供的范围试算', async () => {
    const w = mount(ScenarioPanel, {
      props: {
        ranges: { mu: [0.05, 0.2], xi: [100, 500], E_s: [0.0001, 0.001], E_w: [0.00001, 0.001] },
        heavyRanges: { mu: [0.02, 0.25], xi: [80, 600], E_s: [0, 0.002], E_w: [0, 0.002] },
        expert: false,
        busy: false,
      },
    })
    expect(w.text()).not.toContain('重仿真')
    expect(w.get('input[type=number]').attributes('min')).toBe('0.05')
    await w.get('form').trigger('submit')
    expect(w.emitted('run')?.[0]).toEqual(['quick', { mu: 0.125, xi: 300, E_s: 0.00055, E_w: 0.000505 }])
    await w.setProps({ expert: true })
    await w.get('.tabs button:last-child').trigger('click')
    expect(w.get('input[type=number]').attributes('min')).toBe('0.02')
  })
})
