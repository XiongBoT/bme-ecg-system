// Run with the prepared APK assets directory. No real account, device or server.
const assert = require('node:assert/strict');
const path = require('node:path');
const { chromium } = require(require.resolve('playwright', {
  paths: [path.resolve(__dirname, '../../../heartlife/frontend')],
}));

async function main() {
  assert(process.argv[2], 'Pass the assets directory of the classroom APK');
  const root = path.resolve(process.argv[2]);
  const browser = await chromium.launch({channel: process.env.BROWSER_CHANNEL || 'msedge'});
  try {
    const page = await browser.newPage({viewport: {width: 320, height: 600}, isMobile: true, hasTouch: true});
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    page.setDefaultTimeout(8000);
    const origin = 'https://phone.invalid';
    async function back(preferButton = false) {
      const button = page.getByRole('button', {name:'‹ 返回', exact:true});
      if (preferButton && await button.isVisible()) await button.click();
      else assert.equal(await page.evaluate(() => window.ecgLinkedBack()), true);
    }
    await page.route('**/*', route => {
      const url = new URL(route.request().url());
      if (url.origin !== origin) return route.abort();
      const file = url.pathname === '/' ? 'phone/phone.html' :
        url.pathname.slice(1).replace(/^assets\//, 'web/').replace(/^life-assets\//, 'life/');
      if (!/^(phone|web|life|studio-assets)\/[\w.-]+$/.test(file)) return route.abort();
      return route.fulfill({path: path.join(root, file),
        ...(file.endsWith('.mjs') ? {contentType: 'application/javascript'} : {})});
    });
    await page.goto(origin);
    await page.fill('#name', 'replay-test');
    await page.fill('#password', crypto.randomUUID());
    await page.click('#create');
    await page.click('#replay');
    const selects = page.locator('#screen select');
    const records = await selects.first().locator('option').evaluateAll(
      options => options.map(o => ({key: o.value, label: o.textContent})));
    assert.equal(records.length, 24);
    for (const [i, record] of records.entries()) {
      const ticks = [1800, 3000, 600][i % 3];
      await selects.first().selectOption(record.key);
      await selects.last().selectOption(String(ticks));
      await page.getByRole('button', {name:'查看报告', exact:true}).click();
      await page.getByText('本地解读', {exact:true}).waitFor();
      assert((await page.innerText('#screen h1')).includes(record.label));
      assert((await page.innerText('#screen')).includes(ticks/10 + ' 秒'));
      assert.match(await page.locator('#screen .grid strong').first().innerText(), /^(\d+\.\d 次\/分|—)$/);
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
      await back(i % 2 === 1);
      assert.equal(await selects.first().inputValue(), record.key);
      assert.equal(await selects.last().inputValue(), String(ticks));
    }
    await selects.last().selectOption('1800');
    await page.getByText('开始回放', {exact:true}).click();
    await page.waitForSelector('#stop');
    assert.equal(await page.evaluate(() => window.ecgLinkedBack()), 'busy');
    await page.click('#stop');
    await page.getByText('本地解读', {exact:true}).waitFor();
    await back(true);
    assert.equal(await selects.last().inputValue(), '1800');
    assert.equal(await selects.first().inputValue(), records.at(-1).key);
    await page.click('[data-tab=home]');
    assert.equal(await page.locator('#records button.card').count(), 0);
    await page.click('#measure');
    await page.click('#start');
    const live = page.locator('#screen .card strong');
    await page.waitForSelector('#stop');
    assert.match(await live.innerText(), / · —$/);
    await page.waitForFunction(() => document.querySelector('#screen .card strong').textContent.includes('次/分'));
    assert.match(await live.innerText(), / · \d+\.\d 次\/分$/);
    await page.click('#stop');
    await page.getByText('本地解读', {exact:true}).waitFor();
    await back(true);
    assert.equal(await page.locator('#records button.card').count(), 1);
    await page.click('#trend');
    assert.match(await page.locator('#screen summary').innerText(), /均值 \d+\.\d 次\/分$/);
    assert.deepEqual(errors, []);
    console.log('24 public reports, return navigation, early stop, history isolation, live rate and trend passed.');
  } finally {
    await browser.close();
  }
}
main().catch(error => { console.error(error); process.exitCode = 1; });
