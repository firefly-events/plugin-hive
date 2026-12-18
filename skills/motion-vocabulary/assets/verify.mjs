import assert from 'node:assert/strict'
import { chromium } from 'playwright'
import { preview } from 'vite'

const browser = await chromium.launch({ args: ['--disable-gpu'], executablePath: process.env.CHROMIUM })
try {
  const server = await preview({ preview: { host: '127.0.0.1', port: 0 } })
  try {
    for (const width of [375, 1280]) {
      const page = await browser.newPage({
        viewport: { width, height: 850 },
        reducedMotion: 'no-preference',
      })
      const errors = []
      page.on('console', (msg) => console.log(msg.text()))
      page.on('pageerror', (error) => errors.push(error.message))
      await page.goto(server.resolvedUrls.local[0])
      await page.waitForSelector('article')
      assert.equal(await page.locator('article').count(), 15)
      await page.evaluate(() => {
        window.shifts = 0
        new PerformanceObserver((list) =>
          list.getEntries().forEach((e) => {
            window.shifts += e.value
            console.log(
              e.value,
              e.sources.map((s) => s.node?.outerHTML?.slice(0, 80) ?? s.node?.textContent).join(','),
            )
          }),
        ).observe({ type: 'layout-shift', buffered: true })
      })
      const geometry = () =>
        page.evaluate(() =>
          Array.from(document.querySelectorAll('article'), (el) => [el.offsetTop, el.offsetHeight]),
        )
      const before = await geometry()
      if (process.env.CAPTURE)
        await page.screenshot({ path: process.env.CAPTURE + width + '.png', fullPage: true })
      const buttons = page.locator('article button')
      for (let i = 0; i < 10; i++) await buttons.nth(i).press('Enter')
      assert.equal(await page.locator('.mv.on').count(), 10)
      assert.equal(await page.locator('input').count(), 5)
      for (const slider of await page.locator('input').all()) {
        await slider.press('End')
        assert.equal(await slider.inputValue(), '100')
      }
      await page.waitForTimeout(810)
      assert.equal(
        await page.locator('.mv-check path').evaluate((el) => getComputedStyle(el).strokeDashoffset),
        '0px',
      )
      assert.deepEqual(await geometry(), before)
      await page.emulateMedia({ reducedMotion: 'reduce' })
      await page.waitForSelector('input', { state: 'detached' })
      for (let i = 0; i < 10; i++) await buttons.nth(i).press('Enter')
      assert.equal(await page.evaluate(() => document.getAnimations().length), 0)
      assert.deepEqual(await geometry(), before)
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), width)
      assert.equal(await page.evaluate(() => window.shifts), 0)
      assert.deepEqual(errors, [])
      console.log(width, '15 studies, preference change, no animation under reduce, zero layout shift')
      await page.close()
    }
  } finally {
    await server.close()
  }
} finally {
  await browser.close()
}
