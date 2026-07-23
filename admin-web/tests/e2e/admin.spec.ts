import { expect, test, type Page, type Route } from '@playwright/test'

const content = {
  version: 1,
  items: [
    {
      key: 'message.unrestricted', kind: 'message', text: 'Good news', draftText: 'Good news', attachmentPath: null, draftAttachmentPath: null,
      draftRevision: null, draftBaseVersion: 1, referenceText: 'Good news', evidenceLevel: 'exact-current', stateScope: null, transitionKey: null,
    },
    {
      key: 'button.unrestricted.thanks', kind: 'button', text: 'Cool, thanks', draftText: 'Cool, thanks', attachmentPath: null, draftAttachmentPath: null,
      draftRevision: null, draftBaseVersion: 1, referenceText: 'Cool, thanks', evidenceLevel: 'exact-current', stateScope: 'unrestricted', transitionKey: 'message.thanks',
    },
  ],
  keyboards: { 'keyboard.unrestricted': [['Cool, thanks']] },
}

async function json(route: Route, body: unknown, status = 200) {
  await route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(body) })
}

async function mockApi(page: Page, authenticated = true, role = 'admin') {
  let loggedIn = authenticated
  await page.route('**/api/admin/v1/**', async (route) => {
    const path = new URL(route.request().url()).pathname
    if (path.endsWith('/auth/me')) return json(route, loggedIn ? { id: 1, username: role, role } : { detail: 'authentication required' }, loggedIn ? 200 : 401)
    if (path.endsWith('/auth/login')) { loggedIn = true; return json(route, { user: { id: 1, username: 'admin', role: 'admin' }, csrfToken: 'csrf' }) }
    if (path.endsWith('/auth/csrf')) return json(route, { csrfToken: 'refreshed-csrf' })
    if (path.endsWith('/overview')) return json(route, { users: 1, limitedUsers: 0, conversationEvents24h: 3, errors24h: 0, contentVersion: 1, botConfigured: false, recentChanges: [] })
    if (path.endsWith('/admins') && route.request().method() === 'GET') return json(route, { items: [{ id: 1, username: 'admin', role: 'admin', isActive: true, lastLoginAt: null }] })
    if (path.endsWith('/admins') && route.request().method() === 'POST') return json(route, { id: 2, username: 'new-admin', role: 'viewer', isActive: true })
    if (path.endsWith('/settings') && route.request().method() === 'GET') return json(route, { botDisplayName: 'Unofficial Status Assistant', defaultLocale: 'en', conversationTtlSeconds: 3600, version: 1, botTokenConfigured: false })
    if (path.endsWith('/settings') && route.request().method() === 'PUT') return json(route, { botDisplayName: 'Unofficial Status Assistant', defaultLocale: 'en', conversationTtlSeconds: 3600, version: 2, botTokenConfigured: true, botTokenHint: '1234••••••••BCDE', botRuntimeState: 'running' })
    if (path.endsWith('/runtime/status')) return json(route, { api: 'running', bot: 'running', botTokenConfigured: true, botUsername: 'test_status_bot' })
    if (path.endsWith('/runtime/reload')) return json(route, { accepted: true })
    if (path.endsWith('/content/preview')) return json(route, { ...content, texts: {}, baseVersion: 1 })
    if (path.endsWith('/content/publish')) {
      const payload = route.request().postDataJSON()
      return payload.changes['message.unrestricted'] === 'Conflict'
        ? json(route, { detail: 'content version conflict' }, 409)
        : json(route, { version: 2 })
    }
    if (path.endsWith('/content/versions')) return json(route, { items: [{ version: 1, status: 'published' }] })
    if (path.endsWith('/content')) return json(route, content)
    if (path.includes('/draft')) { const payload = route.request().postDataJSON(); return json(route, { revision: 1, draftText: payload.text, draftAttachmentPath: payload.attachment_path, baseVersion: 1 }) }
    if (path.endsWith('/telegram-users') && route.request().method() === 'GET') return json(route, { items: [{ telegramUserId: 10001, displayName: 'Test User', kind: 'unrestricted', limitedUntil: null, internalReason: '', version: 1 }], total: 1 })
    if (path.endsWith('/telegram-users/10001/restriction')) {
      const payload = route.request().postDataJSON()
      return payload.internal_reason === 'conflict'
        ? json(route, { detail: 'restriction version conflict' }, 409)
        : json(route, { ...payload, telegramUserId: 10001, version: 2 })
    }
    return json(route, { items: [] })
  })
}

test('login submits credentials and opens the workspace', async ({ page }) => {
  await mockApi(page, false)
  await page.goto('/login')
  await page.getByLabel('账号').fill('admin')
  await page.getByLabel('密码').fill('test-password')
  await page.getByRole('button', { name: '登录' }).click()
  await expect(page).toHaveURL(/workspace\/overview/)
})

test('all message and button rows expose editing controls and preview', async ({ page }) => {
  await mockApi(page)
  await page.goto('/workspace/content')
  await expect(page.getByText('账号当前无限制回复')).toBeVisible()
  await expect(page.getByText('无限制状态：感谢按钮')).toBeVisible()
  await expect(page.getByRole('button', { name: '保存草稿' })).toHaveCount(2)
  await expect(page.getByLabel('附件路径（可选）')).toHaveCount(1)
  await expect(page.getByText('Cool, thanks').last()).toBeVisible()
  await page.locator('textarea').first().fill('Changed')
  await page.getByLabel('附件路径（可选）').fill('welcome.pdf')
  await expect(page.getByRole('button', { name: '发布 (1)' })).toBeEnabled()
  await page.screenshot({ path: 'test-results/content-desktop.png', fullPage: true })
})

test('mobile workspace has no horizontal page overflow', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await mockApi(page)
  await page.goto('/workspace/content')
  await expect(page.getByRole('heading', { name: '文案与按钮' })).toBeVisible()
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth)
  expect(overflow).toBe(false)
  await page.locator('textarea').first().fill('Mobile change')
  await page.getByRole('button', { name: '发布 (1)' }).click()
  const dialog = page.getByRole('dialog', { name: '确认发布' })
  await expect(dialog.getByRole('button', { name: '取消' })).toBeVisible()
  await expect(dialog.getByRole('button', { name: '确认发布' })).toBeVisible()
  const box = await page.locator('.el-message-box').boundingBox()
  expect(box?.width).toBeLessThanOrEqual(358)
  await page.screenshot({ path: 'test-results/content-mobile.png', fullPage: true })
})

test('viewer has read-only content controls and cannot open settings', async ({ page }) => {
  await mockApi(page, true, 'viewer')
  await page.goto('/workspace/content')
  await expect(page.getByRole('button', { name: '保存草稿' })).toHaveCount(0)
  await expect(page.getByRole('button', { name: /发布/ })).toHaveCount(0)
  await expect(page.getByRole('link', { name: '系统设置' })).toHaveCount(0)
  await page.goto('/workspace/settings')
  await expect(page).toHaveURL(/workspace\/overview/)
})

test('version history and audit query workflows are available', async ({ page }) => {
  await mockApi(page)
  await page.goto('/workspace/content')
  await page.getByRole('button', { name: '版本历史' }).click()
  await expect(page.getByText('版本 1 · 已发布')).toBeVisible()
  await page.goto('/workspace/audit-logs')
  await expect(page.getByRole('heading', { name: '审计日志' })).toBeVisible()
})

test('operator can edit restriction status and sees optimistic lock conflicts', async ({ page }) => {
  await mockApi(page, true, 'operator')
  await page.goto('/workspace/telegram-users')
  await page.getByRole('button', { name: '编辑' }).click()
  await page.getByLabel('内部原因').fill('manual review')
  await page.getByRole('button', { name: '确认更新' }).click()
  await expect(page.getByText('状态已更新')).toBeVisible()

  await page.getByRole('button', { name: '编辑' }).click()
  await page.getByLabel('内部原因').fill('conflict')
  await page.getByRole('button', { name: '确认更新' }).click()
  await expect(page.getByText('状态已被其他管理员修改，请刷新后重试')).toBeVisible()
})

test('content publish conflict is visible to the administrator', async ({ page }) => {
  await mockApi(page)
  await page.goto('/workspace/content')
  await page.locator('textarea').first().fill('Conflict')
  await page.getByRole('button', { name: '发布 (1)' }).click()
  await page.getByRole('dialog', { name: '确认发布' }).getByRole('button', { name: '确认发布' }).click()
  await expect(page.getByText('内容版本已更新，请刷新后重新发布')).toBeVisible()
})

test('admin can create an administrator and reload runtime configuration', async ({ page }) => {
  await mockApi(page)
  await page.goto('/workspace/admins')
  await page.getByRole('button', { name: '新增管理员' }).click()
  await page.getByLabel('账号').fill('new-admin')
  await page.getByLabel('初始密码').fill('long-test-password')
  await page.getByRole('button', { name: '创建', exact: true }).click()
  await expect(page.getByText('管理员已创建')).toBeVisible()

  await page.goto('/workspace/settings')
  const tokenInput = page.getByLabel('Bot Token')
  await expect(tokenInput).toHaveAttribute('type', 'password')
  await tokenInput.fill('123456789:abcdefghijklmnopqrstuvwxyzABCDE')
  await page.getByRole('button', { name: '保存并应用' }).click()
  await expect(page.getByText('Token 已安全保存，机器人正在连接 Telegram')).toBeVisible()
  await expect(tokenInput).toHaveValue('')
  await expect(page.getByText('1234••••••••BCDE', { exact: true })).toBeVisible()
  await expect(page.getByText('运行状态：运行中', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: '重启 Telegram 机器人' }).click()
  await page.getByRole('dialog', { name: '确认重启机器人' }).getByRole('button', { name: '确认重启' }).click()
  await expect(page.getByText('运行配置已重新加载')).toBeVisible()
})
