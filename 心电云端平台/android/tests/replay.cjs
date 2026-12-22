// Run with the prepared APK assets directory. No real account, device or server.
const assert = require('node:assert/strict');
const path = require('node:path');
const { chromium } = require(require.resolve('playwright', {
  paths: [path.resolve(__dirname, '../../../heartlife/frontend')],
}));

async function profileExport(browser,root,paired) {
  const fs=require('node:fs');
  const page=await browser.newPage();
  const origin=paired?'https://workbench.invalid':'https://cloud.invalid';
  const html=fs.readFileSync(path.join(root,'web',paired?'linked.html':'index.html'),'utf8');
  await page.route('**/*',r=>r.request().url()===origin+'/'?
    r.fulfill({contentType:'text/html',body:html.replace(/<script[^>]*><\/script>/g,'')}):r.abort());
  await page.goto(origin);
  await page.addScriptTag({path:path.join(root,'web/health_core.js')});
  await page.addScriptTag({path:path.join(root,'web/unified.js')});
  const results=await page.evaluate(async paired=>{
    window.state={filters:{},sessions:[],ready:true,epoch:1,unifiedCloud:!paired,user:{username:'test'}};
    window.HealthAssistant={updateShortcut(){}};
    window.UnifiedHealth.start();
    const outcomes=['cancelled','failed','saved'];
    const calls=[];
    window.fetch=async url=>{
      calls.push(url);
      return Response.json({profile:{nickname:'test'},journals:[],plans:[]});
    };
    const channel=new MessageChannel();
    channel.port1.onmessage=e=>{
      if(JSON.parse(e.data).profile.nickname==='test')channel.port1.postMessage(outcomes.shift());
    };
    window.dispatchEvent(new MessageEvent('message',{data:'ecg-save-profile',ports:[channel.port2]}));
    const messages=[];
    for(let i=0;i<3;i++){
      const res=await window.healthShell.request(paired?'/api/v1/me/export':'/heartlife/api/v1/me/export');
      const value=await res.json();
      messages.push(res.ok?value.profile.nickname:value.error.message);
    }
    return {messages,calls};
  },paired);
  assert.deepEqual(results.calls,Array(3).fill(paired?'/api/v1/me/export':'/api/life-ui/me/export'));
  assert.deepEqual(results.messages,['已取消导出。','导出失败，请检查文件位置和可用空间。','test']);
  await page.close();
}

async function syncBannerLayout(browser,root) {
  const page=await browser.newPage();
  const origin='https://cloud.invalid';
  const html=require('node:fs').readFileSync(path.join(root,'web/index.html'),'utf8');
  await page.route('**/*',route=>{
    const url=new URL(route.request().url());
    if(url.origin!==origin)return route.abort();
    if(url.pathname==='/')return route.fulfill({contentType:'text/html',body:html.replace(/<script[^>]*><\/script>/g,'')});
    if(/^\/assets\/[\w-]+\.css$/.test(url.pathname))
      return route.fulfill({path:path.join(root,'web',path.basename(url.pathname))});
    return route.abort();
  });
  await page.goto(origin);
  await page.evaluate(()=>{
    const shell=document.querySelector('#workspace-shell');
    document.body.replaceChildren(shell);
    shell.hidden=false;
    shell.classList.add('unified');
    shell.dataset.section='journal';
    shell.querySelector('.topbar').insertAdjacentHTML('afterend',
      '<div class="sync-banner"><span>暂时无法同步，联网后自动重试。请保留两个窗口。</span><button>停止</button></div>');
  });
  for(const width of [1366,900,721,390,320]){
    await page.setViewportSize({width,height:800});
    const visible=await page.locator('.sync-banner span').evaluate(label=>{
      const nav=document.querySelector('.desktop-nav').getBoundingClientRect();
      const box=label.getBoundingClientRect();
      return box.left>=nav.right && label.parentElement.getBoundingClientRect().right<=innerWidth &&
        document.elementFromPoint(box.left+3,box.top+5)===label;
    });
    assert(visible,'The sidebar obscures the sync notice at '+width+'px');
  }
  await page.emulateMedia({media:'print'});
  assert.equal(await page.locator('.sync-banner').isVisible(),false);
  await page.close();
}

async function main() {
  assert(process.argv[2], 'Pass the assets directory of the classroom APK');
  const root = path.resolve(process.argv[2]);
  const browser = await chromium.launch({channel: process.env.BROWSER_CHANNEL || 'msedge'});
  try {
    await syncBannerLayout(browser,root);
    await profileExport(browser,root,true);
    await profileExport(browser,root,false);
    console.log('Paired and cloud profile export response handling passed.');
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
    // A pre-upgrade encrypted profile must survive the first write to IndexedDB.
    const legacyPassword=crypto.randomUUID();
    await page.evaluate(async pass=>{
      const {unlock,profileStorage}=await import('/phone/phone-store.mjs');
      const legacy=await unlock(localStorage,'migration',pass,true);
      await legacy.change(s=>s.posts.push('old note'));
      const upgraded=await unlock(profileStorage(),'migration',pass);
      await upgraded.change(s=>s.posts.push('new note'));
    },legacyPassword);
    await page.reload();
    assert.deepEqual(await page.evaluate(async pass=>{
      const {unlock,profileStorage}=await import('/phone/phone-store.mjs');
      return (await unlock(profileStorage(),'migration',pass)).state.posts;
    },legacyPassword),['old note','new note']);
    console.log('Encrypted profile migration and reload passed.');
    await page.fill('#name','migration');
    await page.fill('#password',legacyPassword);
    await page.click('#login');
    await page.click('#mine');
    await page.click('#weekly');
    await page.locator('.hl-chart-box svg').waitFor({state:'attached'});
    await page.waitForFunction(()=>{
      const chart=document.querySelector('#life-host').shadowRoot.querySelector('.hl-chart-box svg');
      return chart?.clientHeight>80 && chart.clientWidth>100;
    });
    await page.reload();
    await page.fill('#name', 'replay-test');
    await page.fill('#password', crypto.randomUUID());
    await page.click('#create');
    await page.click('[data-tab=discover]');
    const notes = page.getByRole('button',{name:'交流笔记'});
    const entry = page.locator('#screen textarea');
    await notes.click();
    await entry.fill('draft-1222');
    await page.getByRole('button',{name:'百科'}).click();
    const query = page.locator('#screen input[type=search]');
    await query.fill('ST');
    const upper = await page.locator('#screen section').innerText();
    assert.match(upper,/欧洲 ST-T/);
    await query.fill('st');
    const lower = await page.locator('#screen section').innerText();
    await query.fill('no-such-topic-1222');
    const empty = await page.locator('#screen section').innerText();
    await notes.click();
    const draft = await entry.inputValue();
    assert.deepEqual({caseInsensitive:lower===upper,emptyHint:empty.includes('未找到'),draft},
      {caseInsensitive:true,emptyHint:true,draft:'draft-1222'});
    await page.click('[data-tab=home]');
    await page.click('[data-tab=discover]');
    await notes.click();
    assert.equal(await entry.inputValue(),'draft-1222');
    const save = page.getByRole('button',{name:'保存笔记'});
    await save.click();
    await page.getByText('draft-1222',{exact:true}).waitFor();
    assert.equal(await entry.inputValue(),'');
    await save.click();
    await page.getByText('请先填写笔记内容。',{exact:true}).waitFor();
    assert.equal(await page.getByText('draft-1222',{exact:true}).count(),1);
    await entry.fill('second draft');
    page.once('dialog',d=>d.accept());
    await page.getByRole('button',{name:'删除',exact:true}).click();
    await page.getByText('draft-1222',{exact:true}).waitFor({state:'detached'});
    assert.equal(await entry.inputValue(),'second draft');
    await page.click('[data-tab=home]');
    console.log('Offline search, empty results, draft, save and delete passed.');
    await page.click('#more summary');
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
      await page.getByText('查看波形与信号质量', {exact:true}).waitFor();
      assert((await page.innerText('#screen h1')).includes(record.label));
      assert((await page.innerText('#screen')).includes(ticks/10 + ' 秒'));
      assert.match(await page.locator('#screen .report-rate').innerText(), /^平均心率 \d+\.\d 次\/分$/);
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
    await page.getByText('查看波形与信号质量', {exact:true}).waitFor();
    await back(true);
    assert.equal(await selects.last().inputValue(), '1800');
    assert.equal(await selects.first().inputValue(), records.at(-1).key);
    await page.click('[data-tab=home]');
    assert.equal(await page.locator('#records button.card').count(), 0);
    await page.click('#measure');
    const live = page.locator('#screen .card strong');
    await page.waitForSelector('#stop');
    assert.match(await live.innerText(), / · 正在获取心率$/);
    await page.waitForFunction(() => document.querySelector('#screen .card strong').textContent.includes('次/分'));
    assert.match(await live.innerText(), / · \d+\.\d 次\/分$/);
    await page.click('#stop');
    await page.getByText('查看波形与信号质量', {exact:true}).waitFor();
    await back(true);
    assert.equal(await page.locator('#records button.card').count(), 1);
    await page.click('#more summary');
    await page.click('#trend');
    assert.match(await page.locator('#screen summary').innerText(), /均值 \d+\.\d 次\/分$/);
    assert.deepEqual(errors, []);
    console.log('24 public reports, return navigation, early stop, history isolation, live rate and trend passed.');
  } finally {
    await browser.close();
  }
}
main().catch(error => { console.error(error); process.exitCode = 1; });
