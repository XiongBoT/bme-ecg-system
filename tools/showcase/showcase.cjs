const { chromium } = require('playwright-core');
const { randomBytes } = require('node:crypto');
const assert = require('node:assert/strict');

const origin = process.argv[2];
assert.match(origin, /^http:\/\/127\.0\.0\.1:\d+$/);
const instances = [];
const verify = process.argv.includes('--verify');
const sleep = ms => new Promise(r => setTimeout(r, ms));

async function get(p, url) {
  const res = await p.request.get(url, {
    maxRedirects: 0,
    timeout: 20000
  });
  if (!res.ok()) throw Error('GET ' + new URL(url).pathname + ' ' + res.status());
  return res.json();
}

async function seed(left, right, life, a, h) {
  const me = '/api/v1/me/',
    lifeAuth = {
      'X-CSRF-Token': h.csrf_token
    },
    ecgAuth = {
      'X-CSRF-Token': a.csrf_token
    };
  const put = async (name, data = {}) => {
    const r = await right.request.put(life + me + name, {
      data,
      headers: {
        ...lifeAuth,
        Origin: life,
        Referer: life + '/'
      },
      maxRedirects: 0
    });
    if (!r.ok()) throw Error('PUT ' + name.split('/')[0] + ' ' + r.status());
  };
  const personal = await get(left, origin + '/api/studio/personal');
  assert(personal.device.pending && personal.count === 0);
  const dev = personal.device.code;
  const request = await send(right, life, me + 'ecg/measurements', {
    device_id: dev,
    duration_s: 60,
    simulation: 'flat',
    request_key: randomBytes(16).toString('hex')
  }, lifeAuth);
  const task = request.measurement.id,
    start = Date.now();
  const today = new Intl.DateTimeFormat('sv-SE', {
    timeZone: 'Asia/Shanghai'
  }).format(new Date());
  const now = Date.parse(today + 'T00:00:00Z');
  const days = 8 + (new Date(now).getUTCDay() + 6) % 7;
  const date = i => new Date(now + (i - days + 1) * 86400000).toISOString().slice(0, 10);
  const notes = [
    [435, 25, 'good', '下课后沿操场走了几圈，回来整理实验笔记。'],
    [405, 15, 'neutral', '小组讨论结束得晚，午后在图书馆外散步。'],
    [465, 40, 'very_good', '傍晚和同学打羽毛球，晚上放下手机早些休息。'],
    [420, 30, 'good', '步行去实验楼，课间在走廊做了拉伸。'],
    [390, 20, 'neutral', '调试课程项目到晚上，今天的活动集中在午休。'],
    [480, 60, 'very_good', '上午沿湖骑行，下午整理了一周的照片。'],
    [455, 35, 'good', '晚饭后绕校园走了一圈，提前收好明天的书包。'],
    [440, 25, 'good', '实验课后步行回宿舍，晚上复盘小组分工。'],
    [410, 20, 'neutral', '下午在机房做数据分析，课间到楼下走了走。'],
    [460, 45, 'very_good', '天气晴朗，和同学一起在操场慢跑。'],
    [430, 30, 'good', '今天换了条路步行去食堂，经过了校园花园。'],
    [400, 15, 'neutral', '整理汇报材料的时间较长，下午做了一组拉伸。'],
    [475, 50, 'very_good', '周末去公园散步，回来做了一份简单的晚餐。']
  ];
  const plans = ['记录昨晚睡眠', '午后离座拉伸 5 分钟', '晚饭后散步 20 分钟'];
  const ids = [];
  for (const title of plans) {
    ids.push((await send(right, life, me + 'plans', {
      title,
      start_date: date(0)
    }, lifeAuth)).id);
  }
  for (let i = 0; i < days; i++) {
    const [sl, act, mood, note] = i === days - 1 ? [420, 35, 'good',
      '午休时沿校园步道走了一圈，回到教室后整理了这周的睡眠记录。'] : notes[i];
    await put('journals/' + date(i), {
      sleep_minutes: sl,
      activity_minutes: act,
      mood,
      note
    });
    for (let j = 0; j < ids.length; j++) {
      if (i === days - 1 ? j === 2 : (j === 2 && [1, 4].includes(i % 7)) || (j === 1 && i % 7 === 3))
        continue;
      await put('plans/' + ids[j] + '/checkins/' + date(i));
    }
  }
  const week = await get(right, life + me + 'weekly-report?week_start=' + date(0));
  assert.equal(week.activity.total_minutes, 225);
  assert(week.journal_days === 7 && week.plans.completed === 18 && week.plans.due === 21);
  assert.equal((await get(right, life + me + 'weekly-report')).journal_days, days - 7);
  console.log('日记', days, '天 · 上周完成', week.plans.completed, '/', week.plans.due, '· 活动', week.activity
    .total_minutes, '分钟 · 平均睡眠', week.sleep.mean_minutes, '分钟');
  for (;;) {
    const live = await get(left, origin + '/api/studio/live/' + task);
    if (live.ticks >= 300) break;
    if (live.status === 'failed' || Date.now() - start > 120000) throw Error('模拟终端未能准备好');
    await left.locator('progress').evaluate((el, n) => {
      el.value = n;
      document.querySelector('strong').textContent = (n / 10).toFixed(1) + ' / 30 秒'
    }, live.ticks);
    await sleep(550);
  }
  await left.locator('strong').evaluate(el => {
    el.textContent = '正在整理 11 条模拟测量';
    document.querySelector('progress').value = 300
  });
  await send(left, origin, '/api/measurements/' + task + '/stop', {}, ecgAuth);
  let ready;
  for (let i = 0; i < 50; i++) {
    ready = (await get(left, origin + '/api/measurements')).measurements.find(t => t.id === task);
    if (ready?.status === 'completed') break;
    await sleep(400);
  }
  assert(ready?.session_id);
  const data = await get(left, origin + '/api/studio/record/' + ready.session_id);
  assert(data.quality < 1 && data.ticks >= 300);
  const added = await send(left, origin, '/api/studio/device/' + dev + '/claim', {}, ecgAuth);
  assert.equal(added.added, 10);
  assert.equal((await get(left, origin + '/api/studio/personal')).count, 11);
  const summary = await get(right, life + me + 'ecg/summary?period=day&include_demo=true&anchor=' +
    today);
  assert.equal(summary.trends.total_records, 0);
  assert(summary.demo_records.some(r => r.session_id === ready.session_id && r.simulation === 'flat' &&
    r.quality === data.quality));
  assert.equal((await get(right, life + me + 'ecg/weekly-summary')).total_records, 0);
  console.log('模拟心电 11 条 · 平直干扰记录', data.ticks / 10, '秒 · 质量', data.quality, '· 实采 0 条');
  return date(0);
}

async function session(x, w) {
  const browser = await chromium.launch({
    channel: 'msedge',
    headless: verify,
    args: ['--no-first-run', '--disable-background-networking', '--disable-sync',
      '--no-proxy-server',
      '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE localhost, EXCLUDE 127.0.0.1',
      '--window-position=' + x + ',0', '--window-size=' + w + ',980'
    ]
  });
  instances.push(browser);
  const context = await browser.newContext({
    viewport: null
  });
  const page = await context.newPage();
  return page;
}

async function send(page, url, path, data, headers = {}) {
  const response = await page.request.post(url + path, {
    headers: {
      Origin: url,
      Referer: url + '/',
      ...headers
    },
    data,
    maxRedirects: 0,
    timeout: 90000
  });
  if (!response.ok()) throw Error(path + ' ' + response.status());
  return response.json();
}

async function main() {
  const left = await session(0, 850),
    right = await session(850, 850);
  for (const p of [left, right]) {
    const work = p === left;
    await p.setContent(
      '<html lang="zh"><meta charset="utf-8"><title>正在打开心电健康助手</title><style>body{margin:0;display:grid;place-items:center;background:#eff7f6;color:#173a46;font:17px/1.65 "Microsoft YaHei",sans-serif}main{max-width:440px;padding:40px}b,strong{color:#086e63}h1{font-size:32px;line-height:1.3;margin:14px 0}progress{width:100%;accent-color:#087e70;display:block;margin:25px 0 8px}small{color:#476777}</style><main><b>心电健康助手　/　个人工作台</b><h1>' +
      (work ? '正在生成模拟心电' : '正在整理这一周') + '</h1><p>' + (work ? '模拟终端将记录一段含平直干扰的信号，另外还有 10 条历史波形可供复看。' :
        '睡眠、活动、心情与习惯打卡将自动汇入私人周报。模拟心电单独展示。') + '</p>' + (work ?
        '<progress value="0" max="300"></progress><strong>准备终端…</strong>' :
        '<small>心电记录　·　健康周报　·　今日计划</small>') +
      '<p><small>准备完成后自动进入。</small></p></main></html>');
  }
  const cfg = await (await left.request.get(origin + '/api/auth/config', {
    maxRedirects: 0
  })).json();
  const life = new URL(cfg.heartlife_url).origin;
  assert.match(life, /^http:\/\/localhost:\d+$/);
  const random = () => randomBytes(12).toString('hex') + 'D5';
  const tag = randomBytes(3).toString('hex');
  const ecg = {
    username: 'ecg' + tag,
    password: random()
  };
  const heart = {
    account: 'life' + tag,
    password: random()
  };
  await send(left, origin, '/api/auth/register', ecg, {
    'X-ECG-Register': 'local'
  });
  const a = await send(left, origin, '/api/auth/login', ecg);
  const b = await send(right, origin, '/api/auth/login', ecg);
  assert(a.csrf_token && b.csrf_token && a.csrf_token !== b.csrf_token);
  const auth = {
    'X-CSRF-Token': a.csrf_token
  };
  await send(left, origin, '/api/studio/bind/new', {}, auth);
  await send(right, life, '/api/v1/auth/register', {
    ...heart,
    timezone: 'Asia/Shanghai',
    nickname: '林知夏'
  });
  const h = await send(right, life, '/api/v1/auth/login', heart);
  const {
    code
  } = await send(left, origin, '/api/heartlife/link-code', {
    measurement_allowed: true
  }, auth);
  await send(right, life, '/api/v1/me/ecg/link', {
    code
  }, {
    'X-CSRF-Token': h.csrf_token
  });
  console.log('两个工作台会话和独立心伴账号已登录，模拟设备已绑定。');
  const monday = await seed(left, right, life, a, h);
  await Promise.all([left.goto(origin), right.goto(life + '/ecg')]);
  await left.getByText('心伴日记与测量', {
    exact: true
  }).waitFor({
    timeout: 12000
  });
  await right.waitForSelector('#ecg-simulation', {
    timeout: 12000
  });
  await right.selectOption('#ecg-simulation', 'flat');
  const start = right.getByRole('button', {
    name: '开始测量',
    exact: true
  });
  await start.scrollIntoViewIfNeeded();
  assert(await start.isEnabled());
  assert((await right.locator('body').innerText()).includes(ecg.username));
  assert.equal(await left.locator('#account-name').textContent(), ecg.username);
  for (const page of [left, right]) {
    const me = await (await page.request.get(origin + '/api/auth/me')).json();
    assert.equal(me.user.username, ecg.username);
  }
  assert.equal(await right.locator('#ecg-simulation').inputValue(), 'flat');
  await left.locator('#virtual-name').waitFor({
    state: 'visible'
  });
  console.log('两端账号一致，已选中平直干扰实验，可以开始测量。');
  await right.getByRole('button', {
    name: '查看模拟记录'
  }).click();
  await right.locator('.demo-records progress').first().waitFor({
    timeout: 12000
  });
  const week = await right.context().newPage();
  await week.goto(life + '/weekly-report');
  await week.getByRole('button', {
    name: '上一周'
  }).click();
  await week.getByText(monday, {
    exact: false
  }).first().waitFor({
    timeout: 12000
  });
  await week.getByText(/225/).first().waitFor({
    timeout: 10000
  });
  const home = await right.context().newPage();
  await home.goto(life + '/');
  await home.getByText('晚饭后散步 20 分钟', {
    exact: false
  }).first().waitFor({
    timeout: 12000
  });
  await right.evaluate(() => window.scrollTo({
    top: 0,
    behavior: 'instant'
  }));
  if (verify) {
    const check = async page => {
      const text = await page.locator('body').innerText();
      assert.doesNotMatch(text, /按理|案例|举例|例子|样例|示例|演示/);
    };
    await left.locator('#sessions .session').first().waitFor();
    for (const page of [left, right, week, home]) await check(page);
    const page = await right.context().newPage();
    await page.goto(life + '/journal');
    await page.waitForFunction(() => document.querySelector('#journal-note')?.value.includes('午休'));
    assert.doesNotMatch(await page.locator('#journal-note').inputValue(), /【|演示|排练/);
    await page.goto(life + '/community');
    await page.getByText(/晚饭后二十分钟河边散步/).first().waitFor();
    await check(page);
    await page.goto(life + '/knowledge');
    await page.getByText(/单导联心电记录能做什么/).first().waitFor();
    await check(page);
    await right.getByText('查看模拟报告', {exact: true}).first().click();
    await right.waitForSelector('#overview');
    assert.doesNotMatch(await right.locator('#overview').innerText(), /按理|案例|举例|示例|演示/);
    console.log('工作台、心伴、周报、日记、社区、百科和心电报告文案通过检查。');
  }
  await left.bringToFront();
  await home.bringToFront();
  console.log('准备就绪 · 左侧为历史记录，右侧依次为心电、上周周报、心伴首页。');
  if (!verify) await Promise.all([left, right].map(waitForWindowClose));
}

function waitForWindowClose(page) {
  const context = page.context();
  return new Promise(resolve => {
    const check = () => {
      if (!context.pages().length) resolve()
    };
    const watch = tab => tab.once('close', check);
    context.once('close', resolve);
    context.on('page', watch);
    context.pages().forEach(watch);
    check();
  });
}

main().catch(error => {
  console.error('启动失败', error.message.slice(0, 250));
  process.exitCode = 1;
}).finally(() => Promise.allSettled(instances.map(browser => browser.close())));
