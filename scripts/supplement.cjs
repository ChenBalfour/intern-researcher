const {
  out,
  sites,
  save,
  pause,
  parallel,
  browser,
  gate,
  view,
  read
} = require('./probe.cjs');
const path = require('path');
const {
  choose,
  profile,
  publicURL,
  snapshotName
} = require('./settings.cjs');
const pages = {
  zuru: 'https://wecruit.hotjob.cn/SU69fd5a0e1f17c372512fba62/pb/interns.html',
  sp: 'https://careers.shopee.cn/jobs?level=4&limit=50&offset=0',
  mi: 'https://hr.xiaomi.com/website/opportunities.html?project=%E5%AE%9E%E4%B9%A0',
  ant: 'https://talent.antgroup.com/campus-full-list',
  netease: 'https://hr.163.com/job-list.html?workType=1',
  tx: 'https://join.qq.com/post.html?query=p_104'
};
async function fetchPage(b, k) {
    const s = sites.find(x => x.key === k);
    if (!s || s.paused) return;
    const c = await b.newContext({
      locale: 'zh-CN',
      acceptDownloads: false,
      timezoneId: 'Asia/Shanghai'
    });
    c.setDefaultTimeout(6200);
    try {
      let p = await c.newPage();
      await p.goto(pages[k], {
        timeout: 30000,
        waitUntil: 'commit'
      });
      await pause(12500);
      async function snap(p, label) {
        const u = p.url();
        if (!publicURL(u)) return;
        let v = await view(p);
        save(path.join(out, 'supplement', label + '.json'), {
          at: new Date(),
          company: s.company,
          url: u,
          ...v
        });
        console.log(label, v.text.length, v.text.slice(0, 96).replace(/\s+/g, ' '), u.slice(-72));
      }
      let txt = await read(p);
      if (gate.test(txt.slice(0, 120))) {
        console.log(k, 'check access');
        return
      }
      if (k === 'tx') {
        let node = p.getByText('日常实习', {
          exact: true
        }).first().locator('..').locator('..').locator('..').getByText('招聘范围').first();
        await node.hover().catch(() => {});
        await pause(1200);
        await snap(p, 'tx-scope');
        console.log((await read(p)).match(/.{0,35}20[0-9]{2}年.{0,60}/g));
        return
      }
      if (k === 'mi' || k === 'netease') {
        const input = k === 'mi' ? p.locator('input.jobs-search-input:visible').last() : p.locator(
          'input[placeholder*="关键"]:visible').first();
        for (const term of profile.keywords) {
          await input.fill(term);
          await input.press('Enter');
          await pause(6500);
          if (gate.test((await read(p)).slice(0, 180))) {
            console.log(k, 'check_access');
            break
          }
          await snap(p, snapshotName(k, term));
        }
        return
      }
      if (k === 'ant' && !txt) await pause(12000);
      await snap(p, k);
    } finally {
      await c.close()
    }
  }
  (async () => {
    const keys = choose(process.argv.slice(2), Object.keys(pages));
    if (!keys.length) return;
    let b = await browser();
    try {
      await parallel(keys, 3, k => fetchPage(b, k))
    } finally {
      await b.close()
    }
  })()
