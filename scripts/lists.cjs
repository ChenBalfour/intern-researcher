const {
  out,
  sites,
  save,
  go,
  read,
  pause,
  parallel,
  browser,
  context,
  gate
} = require('./probe.cjs');
const path = require('path');
const {
  profile,
  choose,
  snapshotName,
  publicURL
} = require('./settings.cjs');
const routes = {
  ks: ['tr.ant-table-row', '.ant-pagination-next'],
  mt: ['.position_list_item', '.mtd-pagination-next'],
  jd: ['div[class*="positionList_"] > div[class*="item_"]', '.ant-pagination-next'],
  bdance: ['a[href*="/position/"][href*="/detail"]', '.atsx-pagination-next'],
  red: ['div.text-title.text-h4', '.ant-pagination-next'],
  netease: ['.posi-list-card', '.ant-pagination-next'],
  didi: ['a[href*="#/job/"]:has([class*="card-content"])', 'li.ant-pagination-next'],
  tx: ['li.post_box', 'button.btn-next'],
  ali: ['a[class*="PositionListCard--linkContainer"]', 'button.next-next,.next-pagination-next'],
  honor: ['.list-row-item', '.ant-pagination-next']
};
const urls = {
  "red": "https://job.xiaohongshu.com/campus/intern?jobProjects=madang_trainee%2Cother_project",
  "bdance": "https://jobs.bytedance.com/campus/position",
  "mt": "https://zhaopin.meituan.com/web/campus",
  "jd": "https://campus.jd.com/#/jobs?selProjects=45",
  "didi": "https://app.mokahr.com/apply/didiglobal/6222#/jobs",
  "mi": "https://hr.xiaomi.com/website/opportunities.html",
  "zuru": "https://wecruit.hotjob.cn/SU69fd5a0e1f17c372512fba62/pb/school.html",
  "honor": "https://career.honor.com/SU61b9b9992f9d24431f5050a5/pb/interns.html",
  "ant": "https://talent.antgroup.com/campus-list",
  "ali": "https://campus-talent.alibaba.com/campus/position?batchId=100000560002",
  "netease": "https://hr.163.com/job-list.html?workType=1",
  "tx": "https://join.qq.com/post.html?query=p_104"
};

function destination(site, term = '') {
  const base = site.list || urls[site.key] || site.url;
  if (!term || !['tx', 'red'].includes(site.key)) return base;
  const url = new URL(base);
  url.searchParams.set(site.key === 'tx' ? 'keyword' : 'positionName', term);
  return url.toString()
}
const cols = async (p, sel) => p.locator(sel).evaluateAll(els => els.map(x => ({
  text: x.innerText.trim().replace(/\n+/g, '\n'),
  href: x.href || x.querySelector('a[href]')?.href || null,
  id: null
})).filter(x => x.text));
async function scan(p, s, key, term = '', maxPages = 130) {
  let [sel, ns] = routes[key], all = [], seen = new Set(), pageNum = 1, reason = 'limit', last;
  const dest = path.join(out, 'lists', snapshotName(key, term) + '.json');
  const flush = () => save(dest, {
    at: new Date(),
    key,
    term,
    reason,
    pages: seen.size,
    rows: all
  });
  if (term && key === 'bdance') {
    const i = p.locator('input[placeholder*="搜索职位"]:visible,input[placeholder*="关键词"]:visible').first();
    await i.fill(term);
    await i.press('Enter');
    await pause(2800);
  }
  try {
    while (pageNum <= maxPages) {
      if (gate.test((await read(p)).slice(0, 180))) {
        reason = 'check_access';
        break
      }
      let rows = await cols(p, sel);
      if (!rows.length) {
        console.log(key, term, 'empty', (await read(p)).slice(0, 120));
        reason = 'empty';
        break
      }

      let sig = rows[0].text.slice(0, 80) + '|' + rows.at(-1).text.slice(0, 80);
      if (seen.has(sig)) {
        reason = 'repeat';
        break
      }
      seen.add(sig);
      if (key === 'didi') rows.forEach(r => r.text = r.text.replace(/^急\n/, ''));
      all.push(...rows.map(r => ({
        ...r,
        href: publicURL(r.href) ? r.href : null,
        page: pageNum
      })));
      const n = p.locator(ns).last();
      if (pageNum === 1) console.log(key, term, rows.length, rows[0].text.slice(0, 34));
      if (!(await n.count())) {
        reason = 'no_next';
        break
      }
      if (await n.evaluate(x => x.matches(':disabled,[aria-disabled=true],.disabled') || x.className
          .includes('disabled') || x.querySelector('button:disabled') != null)) {
        reason = 'end';
        break
      }
      if (pageNum === maxPages) break;
      if (pageNum % 4 === 1) flush();
      await pause(1100);
      await n.click({
        timeout: 3600
      });
      await pause(650);
      await p.waitForFunction(([sel, t]) => {
        let x = document.querySelector(sel);
        return x && x.innerText.trim().replace(/\n+/g, '\n') !== t
      }, [sel, rows[0].text], {
        timeout: 5000
      }).catch(() => {});
      await pause(180);
      pageNum++;
    }
  } catch (e) {
    reason = 'partial';
    console.log(key, e.name)
  } finally {
    flush();
    console.log(key, term, seen.size, all.length, reason)
  }
}
async function run(b, key) {
  const s = sites.find(s => s.key === key);
  if (!s || s.paused) return;
  const c = await context(b);
  try {
    let p = await c.newPage();
    if (['tx', 'red'].includes(key)) {
      for (const term of profile.keywords) {
        const status = await go(p, destination(s, term), 5800);
        if ([401, 403, 429].includes(status) || gate.test((await read(p)).slice(0, 180))) {
          console.log(key, 'check_access');
          break
        }
        await scan(p, s, key, term, 8);
        if (gate.test((await read(p)).slice(0, 180))) break;
      }
      return;
    }
    const status = await go(p, destination(s), 5800);
    if ([401, 403, 429].includes(status) || gate.test((await read(p)).slice(0, 180))) {
      console.log(key, 'check_access');
      return
    }
    if (key === 'bdance') {
      await p.getByText('稍后再说', {
        exact: true
      }).first().click({
        timeout: 1200
      }).catch(() => {});
      if (profile.types?.length === 1 && profile.types[0] === '日常实习') {
        await p.getByText('日常实习', {
          exact: true
        }).first().click({
          timeout: 2000
        }).catch(() => {});
        await pause(1400);
      }
      for (const word of profile.keywords) {
        if (gate.test((await read(p)).slice(0, 180))) break;
        await scan(p, s, key, word, 8);
      }
    } else await scan(p, s, key)
  } finally {
    await c.close()
  }
}
async function main() {
  const keys = choose(process.argv.slice(2), Object.keys(routes));
  if (!keys.length) return;
  const b = await browser();
  try {
    await parallel(keys, 3, k => run(b, k))
  } finally {
    await b.close()
  }
}
module.exports = {
  scan,
  run,
  urls,
  cols,
  routes,
  destination
};
if (require.main === module) main().catch(e => {
  console.error(e);
  process.exitCode = 1
});
