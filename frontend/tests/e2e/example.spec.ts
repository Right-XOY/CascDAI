import { test, expect, type Page } from '@playwright/test'
import { randomBytes } from 'node:crypto'
async function signIn(page: Page, name = 'officer') {
  await page.goto('/')
  await page.getByPlaceholder('请输入用户名').fill(name)
  await page.getByPlaceholder('请输入密码').fill(process.env['E2E_' + name.toUpperCase()]!)
  await page.getByRole('button', { name: '登录工作台' }).click()
  await expect(page.getByRole('heading', { name: '态势总览' })).toBeVisible({ timeout: 15000 })
  await expect(page.getByText('源区', { exact: true })).toBeVisible()
}
const menu = (page: Page, name: string) => page.getByRole('navigation').getByRole('link', { name })
const click = (page: Page, name: string) =>
  page.getByRole('button', { name, exact: true }).first().click()
async function checkIcpFooter(page: Page) {
  const footer = page.locator('footer.icp')
  await expect(footer).toHaveText('备案信息：浙ICP备2026113146号-1', { useInnerText: true })
  const link = footer.getByRole('link')
  await expect(link).toBeVisible()
  await expect(link).toHaveText('浙ICP备2026113146号-1')
  await expect(link).toHaveAttribute('href', 'https://beian.miit.gov.cn/')
  await expect(link).toHaveAttribute('target', '_blank')
  await expect(link).toHaveAttribute('rel', /noopener/)
  const inset = await link.evaluate((el) => {
    const bounds = el.getBoundingClientRect()
    return {
      right: document.documentElement.clientWidth - bounds.right,
      bottom: document.documentElement.scrollHeight - window.scrollY - bounds.bottom,
    }
  })
  expect(inset.right).toBeGreaterThanOrEqual(12)
  expect(inset.right).toBeLessThanOrEqual(41)
  expect(inset.bottom).toBeCloseTo(12, 0)
}
test.beforeEach(async ({ page }) => {
  page.setDefaultTimeout(10000)
  page.on('pageerror', (error) => {
    throw error
  })
  page.on('console', (msg) => {
    if (msg.type() === 'error') console.log('Console error:', msg.text().slice(0, 250))
  })
})
test('首次加载在入口脚本前显示品牌，刷新不重播，支持减少动态效果', async ({ page }) => {
  const opening = page.locator('#opening')
  for (const first of [true, false]) {
    let release!: () => void
    const pending = new Promise<void>((resolve) => (release = resolve))
    await page.route(
      '**/src/main.ts*',
      async (route) => {
        await pending
        await route.continue()
      },
      { times: 1 },
    )
    try {
      if (first) await page.goto('/', { waitUntil: 'commit' })
      else await page.reload({ waitUntil: 'commit' })
      await expect(page.locator('#app')).toBeAttached()
      if (first) {
        await expect(opening).toBeVisible()
        await expect(opening).toHaveCSS('pointer-events', 'none')
        await expect(opening).toContainText('CascDAI')
        await page.emulateMedia({ reducedMotion: 'reduce' })
        expect(await opening.evaluate((el) => el.getAnimations({ subtree: true }).length)).toBe(0)
        await page.emulateMedia({ reducedMotion: 'no-preference' })
        await expect(opening.locator('#opening-peaks')).toHaveCSS('animation-name', 'unfold')
      } else {
        await expect(opening).toHaveCount(0)
      }
    } finally {
      release()
    }
    await expect(page.getByLabel('用户名', { exact: true })).toBeEditable()
    await expect(opening).toHaveCount(0)
    await expect(page.locator('.brand img')).toHaveCSS('opacity', '1')
  }
})
test('登录页支持键盘操作、密码显隐与错误恢复', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 667 })
  await page.goto('/login')
  await expect(page.getByRole('button', { name: '登录工作台' })).toBeInViewport({ ratio: 1 })
  await checkIcpFooter(page)
  const username = page.getByLabel('用户名', { exact: true })
  const password = page.getByLabel('密码', { exact: true })
  await username.fill('officer')
  await username.press('Tab')
  await expect(password).toBeFocused()
  await password.fill('sample-input')
  await password.dispatchEvent('keydown', { key: 'CapsLock', modifierCapsLock: true })
  await expect(page.getByRole('status')).toHaveText('大写锁定已开启')
  await click(page, '显示密码')
  await expect(password).toHaveAttribute('type', 'text')
  await expect(password).toBeFocused()
  await click(page, '隐藏密码')
  await expect(password).toHaveAttribute('type', 'password')
  await page.getByLabel('记住用户名').check()
  await expect(page.getByRole('status')).toHaveCount(0)

  await page.route('**/api/v1/auth/login', (route) => route.fulfill({ status: 401 }))
  await password.press('Enter')
  await expect(page.getByRole('alert')).toContainText('账号或密码有误')
  await expect(username).toHaveValue('officer')
  expect(await page.evaluate(() => localStorage.getItem('casc-username'))).toBeNull()
  await password.fill('edited-input')
  await expect(page.getByRole('alert')).toHaveCount(0)
  await expect(page.getByRole('button', { name: '登录工作台' })).toBeEnabled()
})
test('复盘、标尺、预警、试算与报告导出', async ({ page }, info) => {
  await page.goto('/')
  await expect(page.getByRole('heading', { name: '账号登录' })).toBeVisible()
  await expect(page.getByText('仅用于历史复盘研究，不能用于实时预警')).toHaveCount(0)
  await checkIcpFooter(page)
  await page.evaluate(() => document.fonts.ready)
  await page.screenshot({ path: info.outputPath('login.png') })
  await signIn(page)
  await checkIcpFooter(page)
  await expect(menu(page, '规则与策略')).toHaveCount(0)
  await expect(page.getByText('L2 警戒', { exact: true })).toBeVisible()
  await expect(page.locator('.keys .signal .tag, .app-note')).toHaveCount(0)
  await expect(page.getByText(/参考轨末态|距离包络无法确认口岸可达|历史回放评估为/)).toHaveCount(0)
  await expect(page.locator('.banner .summary')).toContainText('行动窗口')
  await expect(page.locator('.keys .sparkline')).toHaveCount(5)
  await page.screenshot({
    path: info.outputPath('overview.png'),
    fullPage: true,
    animations: 'disabled',
  })
  await test.step('总览切换走势和标尺，图例与图层面板同步', () => checkOverview(page))
  await click(page, '查看潜热通量详情')
  await expect(page.getByText('近期走势')).toBeVisible()
  await expect(page.locator('.el-drawer canvas')).toBeVisible()
  await expect(page.locator('.el-drawer .marks')).toHaveCSS('display', 'grid')
  expect((await page.locator('.el-drawer .marks').boundingBox())!.height).toBeLessThan(30)
  await page.screenshot({ path: info.outputPath('signals.png') })
  await click(page, '多窗口对照')
  await page.keyboard.press('Escape')
  await menu(page, '预警与行动').click()
  await expect(page.getByText('核对预案并通知责任人', { exact: false })).toBeVisible()
  await expect(page.locator('.banner .summary')).toContainText('历史回放评估为')
  await expect(page.getByText(/示例内容，待专家审核|滚动时段累计|无法据此推断/)).toHaveCount(0)
  await expect(page.getByRole('img', { name: '逐小时滚动累计条件首达占比' })).toBeVisible()
  await expect(page.locator('.loading-skeleton')).toHaveCount(0)
  await page.screenshot({ path: info.outputPath('warning.png'), animations: 'disabled' })
  await page.getByRole('button', { name: /L3 紧急/ }).click()
  await expect(page.getByText('备用预案', { exact: false })).toBeVisible()
  await menu(page, '链式推演').click()
  await click(page, '播放流深')
  await expect(page.getByText(/情景推演仅供历史对照|不能由此推断单一参数/)).toHaveCount(0)
  await expect(page.locator('.simulation form > small')).toHaveCount(0)
  await expect(page.getByText('60 s', { exact: true })).toBeVisible()
  await click(page, '暂停')
  await click(page, '开始试算')
  await expect(page.getByText(/采用样本/)).toBeVisible()
  await expect(page.locator('.pin.trial')).toBeInViewport({ ratio: 1 })
  await page.screenshot({
    path: info.outputPath('simulation.png'),
    fullPage: true,
    animations: 'disabled',
  })
  await menu(page, '解读报告').click()
  await click(page, '生成报告')
  await expect(page.getByText('01　态势摘要')).toBeVisible({ timeout: 20000 })
  await page.getByLabel('查看引用').selectOption({ index: 1 })
  await expect(page.locator('article pre')).toContainText('policy_version')
  await page.keyboard.press('Escape')
  for (const format of ['pdf', 'html', 'md']) {
    await page.getByLabel('导出格式').selectOption(format)
    const download = page.waitForEvent('download')
    await click(page, '导出')
    const file = await download
    expect(file.suggestedFilename().endsWith('.' + format)).toBe(true)
    expect(await file.failure()).toBeNull()
  }
  await menu(page, '数据与任务').click()
  await click(page, '数据资产')
  await click(page, '质量摘要')
  await expect(page.getByText('校验和')).toBeVisible()
})
async function checkOverview(page: Page) {
  const signals = page.locator('.keys')
  const ticks = signals.getByRole('button', { name: '阈值标尺' })
  await ticks.press('Enter')
  await expect(ticks).toBeFocused()
  await expect(ticks).toHaveAttribute('aria-pressed', 'true')
  await expect(signals.locator('.scale')).toHaveCount(5)
  await click(page, '近期走势')
  await expect(ticks).toHaveAttribute('aria-pressed', 'false')
  await expect(signals.locator('.sparkline')).toHaveCount(5)

  const track = page.getByRole('button', { name: '保守轨', exact: true })
  await track.press('Space')
  await expect(page.locator('.plane g.conservative')).toHaveCount(0)
  await expect(page.locator('.plane g.fluidized')).toHaveCount(1)
  await click(page, '地图图层')
  const layer = page.getByRole('checkbox', { name: '保守轨' })
  await expect(layer).not.toBeChecked()
  await layer.check()
  await expect(track).toHaveAttribute('aria-pressed', 'true')
  await expect(page.locator('.plane g.conservative')).toHaveCount(1)
  await page.keyboard.press('Escape')
  await click(page, '查看大图')
  await expect(page.locator('.map-block')).toHaveCSS('position', 'fixed')
  await page.keyboard.press('Escape')
  await expect(page.locator('.map-block')).toHaveCSS('position', 'relative')
  await page.getByRole('link', { name: '查看行动窗口' }).click()
  await expect(page.getByRole('heading', { name: '预警与行动' })).toBeVisible()
  await menu(page, '态势总览').click()
}
async function checkTabSwitches(page: Page) {
  await page.emulateMedia({ reducedMotion: 'no-preference' })
  const pane = page.locator('.tab-content')
  const select = async (name: string, reduced = false) => {
    const tab = page.getByRole('button', { name, exact: true })
    await expect(pane).toBeVisible()
    const removed = await tab.evaluate(async (el) => {
      const button = el as HTMLButtonElement
      const current = document.querySelector('.tab-content')!
      button.click()
      await Promise.resolve()
      return !current.isConnected
    })
    expect(removed).toBe(true)
    await expect(tab).toHaveAttribute('aria-pressed', 'true')
    await expect(pane).toHaveCount(1)
    const incoming = page.locator('.tab-content.data-enter, .tab-content .query-result.data-enter')
    await expect(incoming).toHaveCSS('animation-name', reduced ? 'none' : 'content-in')
    if (!reduced) await expect(incoming).toHaveCSS('animation-duration', '0.15s')
  }
  await page.getByLabel('搜索信号').fill('潜热通量')
  await select('下降')
  await expect(pane).toContainText('没有匹配的信号')
  await select('上升中')
  await expect(pane.locator('.signal')).toHaveCount(1)
  await expect(page.getByLabel('搜索信号')).toHaveValue('潜热通量')

  await menu(page, '数据与任务').click()
  await select('数据资产')
  await expect(pane.getByRole('columnheader', { name: '数据集' })).toBeVisible()

  await menu(page, '知识卡片').click()
  await select('术语释义')
  await click(page, '历史案例')
  await click(page, '行动预案')
  await expect(pane.locator('article small').first()).toContainText('行动预案')
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await select('术语释义', true)
  await expect(pane.locator('article small').first()).toContainText('术语释义')
}
test('刷新至少转一圈，阻止连点，慢请求失败后恢复', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'no-preference' })
  await signIn(page)
  const refresh = page.getByRole('button', { name: '刷新数据' })
  let requests = 0
  page.on('request', (request) => {
    if (new URL(request.url()).pathname.endsWith('/overview')) requests++
  })
  const cycle = await refresh.evaluate(async (element) => {
    const button = element as HTMLButtonElement
    const start = performance.now()
    button.click()
    button.click()
    await new Promise(requestAnimationFrame)
    const spinning =
      button.disabled && getComputedStyle(button.querySelector('svg')!).animationName === 'spin'
    while (button.disabled) await new Promise(requestAnimationFrame)
    return { spinning, elapsed: performance.now() - start }
  })
  expect(cycle.spinning).toBe(true)
  expect(cycle.elapsed).toBeGreaterThanOrEqual(800)
  expect(requests).toBe(1)

  await menu(page, '预警与行动').click()
  await expect(page.getByRole('heading', { name: '风险走势' })).toBeVisible()
  let release!: () => void
  const pending = new Promise<void>((resolve) => (release = resolve))
  await page.route('**/api/v1/events/*/warning?*', async (route) => {
    await pending
    await route.fulfill({ status: 404 })
  })
  try {
    await refresh.click()
    await page.waitForTimeout(900)
    await expect(refresh).toBeDisabled()
    await expect(refresh.locator('svg')).toHaveCSS('animation-name', 'spin')
  } finally {
    release()
  }
  await expect(page.getByRole('alert')).toContainText('正在显示上次读取的数据')
  await expect(refresh).toBeEnabled()
})
test('页底数据说明和同级切换支持键盘与减少动态效果', async ({ page }) => {
  await page.setViewportSize({ width: 1143, height: 719 })
  await page.emulateMedia({ reducedMotion: 'no-preference' })
  await signIn(page)
  await menu(page, '信号与阈值').click()
  await expect(page.locator('.signals .signal').first()).toBeVisible()
  const panel = page.locator('details.sources')
  const summary = panel.locator('summary')
  const direction = () => summary.evaluate((el) => getComputedStyle(el, '::before').transform)
  await expect(summary).toBeVisible()
  await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight))
  expect(await direction()).toBe('none')
  await summary.click()
  await expect.poll(direction).toBe('matrix(-1, 0, 0, -1, 0, 0)')
  await expect(panel.getByText(/阈值摘要/)).toBeInViewport({ ratio: 1 })
  await summary.press('Enter')
  await expect.poll(direction).toBe('none')
  await expect(panel.locator('ul')).toBeHidden()
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await summary.press('Space')
  await expect(panel.locator('ul')).toBeInViewport({ ratio: 1 })
  expect(await panel.evaluate((el) => el.getAnimations({ subtree: true }).length)).toBe(0)
  await test.step('同级切换只淡入新内容，保留搜索条件和最后一次选择', () => checkTabSwitches(page))
})
test('管理员可以预览、修订、启用及查看账号', async ({ page }) => {
  await signIn(page, 'admin')
  await menu(page, '规则与策略').click()
  await click(page, '预览')
  await expect(page.getByText(/预览 · L2/)).toBeVisible()
  await click(page, '编辑')
  await click(page, '保存新版本')
  await expect(page.getByText('已保存新版本，尚未启用')).toBeVisible()
  await click(page, '启用')
  await click(page, '确认')
  await expect(page.getByText('版本已启用')).toBeVisible()
  await click(page, '预警策略')
  await click(page, '编辑')
  await page.locator('summary').first().click()
  await expect(page.getByText('添加条件').first()).toBeVisible()
  await page.keyboard.press('Escape')
  await menu(page, '账号管理').click()
  await expect(page.getByText('officer', { exact: true })).toBeVisible()
  await click(page, '新建账号')
  await page.getByLabel('用户名', { exact: true }).fill('test_reader')
  await page.getByPlaceholder('至少 10 位').fill('sample-login-only')
  await click(page, '保存')
  await expect(page.getByText('test_reader', { exact: true })).toBeVisible()
  await menu(page, '知识卡片').click()
  await click(page, '行动预案')
  await expect(page.getByText('示例内容，待专家审核').first()).toBeVisible()
})
test('侧栏收放、跨页动效与减少动态效果偏好', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'no-preference' })
  await page.setViewportSize({ width: 1163, height: 719 })
  await signIn(page)
  const sidebar = page.locator('#sidebar')
  const workspace = page.getByRole('main')
  await expect(sidebar).toHaveCSS('transition-property', 'width')
  const zoom = page.locator('.zoom')
  await expect(zoom).toHaveCSS('flex-direction', 'row')
  await click(page, '收起导航')
  await expect(sidebar).toHaveCSS('width', '76px')
  await expect(page.locator('.work')).toHaveCSS('margin-left', '76px')
  await expect(zoom).toHaveCSS('flex-direction', 'row')
  await expect(page.locator('.pin.source')).toBeInViewport()
  await test.step('等待推演接口时以卡片占位，数据就绪后淡入', async () => {
    let release!: () => void
    const ready = new Promise<void>((resolve) => (release = resolve))
    await page.route(
      '**/api/v1/events/*/simulation?*',
      async (route) => {
        await ready
        await route.continue()
      },
      { times: 1 },
    )
    const skeleton = workspace.locator('.query-body .loading-skeleton[data-layout="event-simulation"]')
    const shimmer = () =>
      skeleton.evaluate((element) => {
        const style = getComputedStyle(element, '::after')
        return [style.animationName, style.animationDuration, style.animationIterationCount]
      })
    try {
      await menu(page, '链式推演').click()
      await expect(skeleton).toBeVisible()
      await expect(skeleton.locator('.simulation .panel')).toHaveCount(4)
      await expect(workspace).toHaveCSS('animation-name', 'page-enter')
      expect(await shimmer()).toEqual(['shimmer', '1.2s', 'infinite'])
      await page.emulateMedia({ reducedMotion: 'reduce' })
      expect((await shimmer())[0]).toBe('none')
      await page.emulateMedia({ reducedMotion: 'no-preference' })
    } finally {
      release()
    }
    const content = workspace.locator('.query-result')
    await expect(content).toHaveCSS('animation-name', 'content-in')
    await expect(content).toHaveCSS('animation-duration', '0.3s')
    await expect(content).toHaveCSS('opacity', '1')
    await expect(skeleton).toHaveCount(0)
  })
  await menu(page, '信号与阈值').click()
  await expect(workspace).toHaveCSS('animation-name', 'page-enter')
  await expect(page.locator('.signal .tag').first()).toBeVisible()
  await click(page, '展开导航')
  await expect(sidebar).toHaveCSS('width', '216px')
  await page.setViewportSize({ width: 764, height: 719 })
  await expect(sidebar).toBeHidden()
  await click(page, '打开导航')
  await expect(sidebar).toBeInViewport({ ratio: 1 })
  await menu(page, '态势总览').click()
  await expect(sidebar).toBeHidden()
  await expect(page.locator('.keys .signal')).toHaveCount(5)
  await page.emulateMedia({ reducedMotion: 'reduce' })
  const modes = page.getByRole('group', { name: '信号显示方式' })
  await modes.getByRole('button', { name: '阈值标尺' }).press('Space')
  await expect(page.locator('.keys .scale')).toHaveCount(5)
  expect(await modes.evaluate((el) => el.getAnimations({ subtree: true }).length)).toBe(0)
  await click(page, '打开导航')
  await menu(page, '预警与行动').click()
  await expect(page.getByRole('heading', { name: '预警与行动' })).toBeVisible()
  await expect(workspace).toHaveCSS('animation-name', 'none')
  await expect(workspace.locator('.query-result')).toHaveCSS('animation-name', 'none')
  await expect(sidebar).toBeHidden()
})
test('窄屏布局、受限页面和退出', async ({ page }, info) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await signIn(page)
  await page.screenshot({ path: info.outputPath('mobile.png'), fullPage: true, animations: 'disabled' })
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390)
  await page.goto('/settings/thresholds')
  await expect(page.getByText(/页面不存在或当前账号无权访问/)).toBeVisible()
  await click(page, '打开导航')
  const logout = page.waitForResponse('**/api/v1/auth/logout')
  await click(page, '退出登录')
  expect((await logout).status()).toBe(200)
  await expect(page).toHaveURL(/login/)
  await test.step('历史走势读取失败时保留总览和标尺，可单独重试', async () => {
    await page.route('**/api/v1/events/*/signals?*', (route) => route.fulfill({ status: 404 }), {
      times: 1,
    })
    await signIn(page)
    await expect(page.locator('.keys .scale')).toHaveCount(5)
    await expect(page.getByText('L2 警戒', { exact: true })).toBeVisible()
    await click(page, '重试')
    await expect(page.locator('.keys .sparkline')).toHaveCount(5)
    await expect(page.locator('.keys .notice')).toHaveCount(0)
  })
  await expect(page.getByText('源区', { exact: true })).toBeVisible()
  await page.setViewportSize({ width: 820, height: 1100 })
  await expect(page.locator('.pin.source')).toBeInViewport()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(820)
})
test('专家重算、切换和启用历史快照，刷新登录凭据', async ({ page }) => {
  await signIn(page, 'expert')
  await menu(page, '数据与任务').click()
  await page.getByLabel('强制重算').check()
  await click(page, '离线分析')
  await click(page, '确认')
  await expect(page.getByText('任务完成')).toBeVisible({ timeout: 30000 })
  await page.getByLabel('选择快照').selectOption({ label: 'v1 · 历史 · 2026-08-26 09:00' })
  await expect(page.getByText(/正在查看历史快照/)).toBeVisible()
  await menu(page, '态势总览').click()
  await expect(page.getByText(/正在查看历史快照/)).toBeVisible()
  await click(page, '设为默认')
  await click(page, '确认')
  await expect(page.getByText('已切换默认快照')).toBeVisible()
  const oldRefresh = await page.evaluate(() => {
    const t = JSON.parse(sessionStorage.getItem('casc-session')!)
    t.access = 'expired'
    sessionStorage.setItem('casc-session', JSON.stringify(t))
    return t.refresh
  })
  await page.reload()
  await expect(page.getByText('源区', { exact: true })).toBeVisible()
  const rotated = await page.evaluate(
    (old) => JSON.parse(sessionStorage.getItem('casc-session')!).refresh !== old,
    oldRefresh,
  )
  expect(rotated).toBe(true)
  await expect(menu(page, '账号管理')).toHaveCount(0)
})
test('无快照事件不混用上个事件的数据', async ({ page }) => {
  await signIn(page, 'admin')
  let release!: () => void
  const ready = new Promise<void>((resolve) => {
    release = resolve
  })
  await page.route('**/api/v1/regions?*', async (route) => {
    await ready
    await route.continue()
  })
  await menu(page, '事件列表').click()
  await expect(page.getByRole('button', { name: '新建事件' })).toBeDisabled()
  release()
  await click(page, '新建事件')
  await expect(page.getByRole('combobox', { name: '区域' })).not.toHaveValue('')
  await page.getByLabel('事件名称').fill('待分析事件')
  await page.getByLabel('事件时刻').fill('2026-12-01T12:30')
  await page.getByLabel('源区经度').fill('90')
  await page.getByLabel('源区纬度').fill('30')
  await click(page, '保存事件')
  await expect(page.getByRole('heading', { name: '待分析事件' })).toBeVisible()
  await page.getByLabel('选择事件').selectOption({ label: '待分析事件' })
  await expect(page.getByText('此事件尚无成功快照', { exact: false })).toBeVisible()
  await expect(page.getByText('L2 警戒', { exact: true })).toHaveCount(0)
})
test('个人设置支持修改资料、切换模型和移除密钥', async ({ page }, info) => {
  await signIn(page, 'expert')
  await click(page, '个人设置')
  const panel = page.getByRole('dialog', { name: '个人设置' })
  const name = panel.getByLabel('显示名', { exact: true })
  const org = panel.getByLabel('所属单位', { exact: true })
  const original = { name: await name.inputValue(), org: await org.inputValue() }
  const secret = panel.getByLabel('API Key', { exact: true })
  const model = panel.getByLabel('模型名称')
  const token = randomBytes(24).toString('hex')
  await expect(panel.getByRole('radio', { name: '平台服务' })).toBeDisabled()
  await expect(secret).toHaveAttribute('type', 'password')
  await secret.fill(token)
  await panel.getByRole('radio', { name: 'DeepSeek' }).check()
  await expect(secret).toHaveValue('')
  await expect(model).toHaveValue('deepseek-flash')
  await name.fill('林晓')
  await org.fill('山地灾害研究中心')
  await click(page, '保存设置')
  await expect(panel.getByRole('alert')).toContainText('请为所选服务填写新的 API Key')
  await secret.fill(token)
  await model.fill('deepseek-demo')
  await click(page, '保存设置')
  await expect(panel.getByRole('status')).toContainText('DeepSeek / deepseek-demo')
  await expect(secret).toHaveValue('')
  await expect(page.getByRole('button', { name: '个人设置' })).toContainText('林晓')
  expect(
    await page.evaluate((s) => JSON.stringify([localStorage, sessionStorage]).includes(s), token),
  ).toBe(false)
  await page.reload()
  await click(page, '个人设置')
  await expect(name).toHaveValue('林晓')
  await expect(org).toHaveValue('山地灾害研究中心')
  await expect(secret).toHaveValue('')
  await expect(secret).toHaveAttribute('placeholder', /留空保留/)
  await expect(model).toHaveValue('deepseek-demo')
  await expect(panel).toBeInViewport({ ratio: 1 })
  await page.screenshot({ path: info.outputPath('settings-desktop.png'), animations: 'disabled' })
  await model.fill('another-model')
  await click(page, '保存设置')
  await expect(panel.getByRole('status')).toContainText('another-model')
  await page.keyboard.press('Escape')
  await expect(panel).toBeHidden()
  await page.setViewportSize({ width: 390, height: 844 })
  await click(page, '打开导航')
  await click(page, '个人设置')
  await expect(panel).toBeInViewport({ ratio: 1 })
  await expect(model).toHaveValue('another-model')
  await page.screenshot({ path: info.outputPath('settings-mobile.png'), animations: 'disabled' })
  await click(page, '移除密钥')
  await click(page, '确认')
  await expect(panel.getByText(/当前跟随平台配置/)).toBeVisible()
  await expect(panel.getByRole('button', { name: '移除密钥' })).toHaveCount(0)
  await name.fill(original.name)
  await org.fill(original.org)
  await click(page, '保存设置')
  await expect(panel.getByRole('button', { name: '保存设置' })).toBeDisabled()
})
if (process.env.CHECK_HEAVY === '1') {
  test('重仿真生成独立情景且正式快照保持不变', async ({ page }) => {
    test.setTimeout(900000)
    await signIn(page, 'expert')
    const before = await page.locator('.selector.ver span').innerText()
    await menu(page, '链式推演').click()
    await click(page, '60 m 重仿真')
    await click(page, '提交重仿真任务')
    await click(page, '确认')
    const result = page.getByRole('link', { name: '查看新情景快照' })
    await expect(result.or(page.locator('.error'))).toBeVisible({ timeout: 850000 })
    await expect(page.locator('.error')).toHaveCount(0)
    await expect(page.locator('.selector.ver span')).toHaveText(before)
    await result.click()
    await expect(page.getByText(/情景推演，不能用于预报/)).toBeVisible()
    await expect(page.getByText('源区', { exact: true })).toBeVisible()
    await expect(page.getByRole('button', { name: '设为默认' })).toHaveCount(0)
    await click(page, '回到当前版本')
    await expect(page.locator('.selector.ver span')).toHaveText(before)
  })
}
