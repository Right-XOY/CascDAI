import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import SignalSparkline from '@/views/dashboard/SignalSparkline.vue'

const start = Date.parse('2026-08-24T09:00:00+08:00')
const end = Date.parse('2026-08-26T09:00:00+08:00')
const recent = { time: '2026-08-25T09:00:00+08:00', value: 12 }

describe('首页信号走势', () => {
  it('短序列从观测日开始，恒定值呈水平线', () => {
    const history = [recent, { ...recent, time: new Date(end).toISOString() }]
    const wrapper = mount(SignalSparkline, { props: { history, start, end } })
    expect(wrapper.get('svg').attributes('aria-label')).toBe('08-25 至 08-26 走势')
    const points = wrapper
      .get('polyline')
      .attributes('points')!
      .split(' ')
      .map((pair) => pair.split(',').map(Number))
    const width = Number(wrapper.get('svg').attributes('viewBox')!.split(' ')[2])
    expect(points[0][0]).toBeCloseTo(width / 2)
    expect(points[0][1]).toBe(points[1][1])
    expect(points[1][0]).toBeGreaterThan(points[0][0])
  })
  it('单个观测值不足以判断走势', () => {
    const wrapper = mount(SignalSparkline, { props: { history: [recent], start, end } })
    expect(wrapper.find('svg').exists()).toBe(false)
    expect(wrapper.text()).toBe('暂无走势')
  })
})
