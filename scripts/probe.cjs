// Guest-only rendering of public recruitment pages. Never attach to a user profile.
const fs = require('fs'),
  path = require('path');
const {
  out,
  sites,
  choose,
  publicURL
} = require('./settings.cjs');
const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
const clean = s => s.replace(/[ \t]+/g, ' ').replace(/\n+/g, '\n').trim();
const gate = /请先登录后|登录后(才可|方可|可见|可查看)|请完成下方验证|请完成安全验证|网络环境存在风险|访问过于频繁|安全校验|滑动滑块|请拖动滑块/;
async function browser() {
  // Prefer the skill's own dependency, then look beside a bundled Node runtime.
  const location = require.resolve('playwright', {
    paths: [__dirname, path.dirname(process.execPath)]
  });
  const { chromium } = require(location);
  return chromium.launch(process.env.INTERN_BROWSER === 'chromium' ? {
    headless: true
  } : {
    channel: 'msedge',
    headless: true
  })
}
async function context(b) {
  const c = await b.newContext({
    locale: 'zh-CN',
    timezoneId: 'Asia/Shanghai',
    viewport: {
      width: 1480,
      height: 1020
    },
    acceptDownloads: false
  });
  await c.route('**/*', r => ['image', 'media', 'font'].includes(r.request().resourceType()) ? r.abort() : r
    .continue());
  c.setDefaultTimeout(5500);
  c.setDefaultNavigationTimeout(23000);
  return c;
}
async function go(p, u, t = 4000) {
  const r = await p.goto(u, {
    waitUntil: 'domcontentloaded'
  });
  await pause(t);
  return r?.status();
}
async function read(p) {
  return clean(await p.locator('body').innerText())
}
async function parallel(jobs, n, worker) {
  const queue = [...jobs];
  await Promise.all(Array.from({
    length: n
  }, async () => {
    while (queue.length) {
      let j = queue.shift();
      try {
        await worker(j)
      } catch (e) {
        console.log(j.key || j, e.name, '未查全');
        process.exitCode = 1
      }
    }
  }))
}

function save(file, data) {
  fs.mkdirSync(path.dirname(file), {
    recursive: true
  });
  fs.writeFileSync(file, JSON.stringify(data, null, 2))
}
async function view(p) {
  let text = await read(p);
  let links = await p.locator('a[href]').evaluateAll(aa => aa.filter(a => a.innerText.trim() && a.href
      .startsWith('https:') && !
      /token=|ticket=|password=|sessionid=|login|sso\.|[?&](sig|authcode|session|cookie)=/i.test(a.href))
    .map(a => [a.innerText.trim().slice(0, 80), a.href]));
  return {
    title: await p.title(),
    text,
    links: links.filter(([, url]) => publicURL(url))
  };
}
async function main() {
  const keys = choose(process.argv.slice(2));
  let b = await browser();
  try {
    await parallel(sites.filter(s => !s.paused && (!keys.length || keys.includes(s.key))), 4, async s => {
      const c = await context(b);
      try {
        const p = await c.newPage();
        let status = await go(p, s.url, 6000),
          v = await view(p);
        if (!publicURL(p.url())) {
          console.log(s.key, "检查访问限制");
          return
        }
        let data = {
          company: s.company,
          at: new Date(),
          status,
          possibleGate: gate.test(v.text),
          ...v
        };
        save(path.join(out, 'public', s.key + '.json'), data);
        console.log(s.key, status, v.text.length, gate.test(v.text), v.text.slice(0, 125).replace(
          /\n/g, ' '));
      } finally {
        await c.close()
      }
    })
  } finally {
    await b.close()
  }
}
module.exports = {
  out,
  sites,
  save,
  go,
  read,
  view,
  pause,
  parallel,
  browser,
  context,
  gate,
  clean
};
if (require.main === module) main().catch(e => {
  console.error(e);
  process.exitCode = 1
})
