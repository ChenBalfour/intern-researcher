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
const {
  choose,
  profile,
  publicURL
} = require('./settings.cjs');
const {
  destination,
  routes
} = require('./lists.cjs');
const fs = require('fs'),
  path = require('path');
async function detail(p, company, title, source) {
  let url = p.url();
  if (!publicURL(url)) return;
  let text = await read(p);
  if (text.length < 100) {
    await pause(6900);
    text = await read(p)
  }
  if ((source.startsWith('jd-') && !text.split('\n').slice(0, 5).includes(title)) || !text.includes(
    title) || gate.test(text.slice(0, 160)) || !(/职责|要求|描述|资格|任职|工作内容|岗位介绍|工作职能|工作范围|工作内容/.test(text))) {
    console.log(source, 'review', url.slice(0, 105), text.slice(0, 78));
    return
  }
  save(path.join(out, 'details', source + '.json'), {
    company,
    source,
    title,
    url,
    at: new Date(),
    text
  });
  console.log(source, title, url.slice(-58));
}
async function run(b, group) {
  let [name, indices] = group.split(':'), key = name.split('_')[0], s = sites.find(u => u.key === key);
  if (!s || s.paused || !/^[a-z][a-z0-9-]*(?:_[a-f0-9]{12})?$/.test(name) || !/^\d+(,\d+)*$/.test(indices))
    return;
  const snapshot = JSON.parse(fs.readFileSync(path.join(out, 'lists', name + '.json')));
  const started = JSON.parse(fs.readFileSync(path.join(out, 'start.json')));
  if (snapshot.at < started.since || (snapshot.term && !profile.keywords.includes(snapshot.term)))
  throw Error('请重新读取本轮列表');
  const items = snapshot.rows;
  const base = destination(s, snapshot.term);
  let jobs = indices.split(',').map(Number).filter(i => items[i]).map(i => [name + '-' + i, items[i]]).sort(
    (a, b) => a[1].page - b[1].page);
  let c = await context(b);
  try {
    let p = await c.newPage(),
      current = 0;
    for (let [source, r] of jobs) {
      let title = r.text.split('\n')[0].trim();
      try {
        if (publicURL(r.href) && new URL(r.href).hostname === new URL(base).hostname) {
          await go(p, r.href, 5000);
          current = 0;
          if (gate.test((await read(p)).slice(0, 180))) break;
          await detail(p, s.company, title, source);
        } else {
          let [sel, ns] = routes[key], url = base;
          if (!current || current > r.page || (key === 'ks' && current !== r.page)) {
            await go(p, key === 'ks' ? url.replace('pageNum=1', 'pageNum=' + r.page) : url, 5400);
            current = key === 'ks' ? r.page : 1;
          }
          while (current < r.page) {
            await p.locator(ns).last().click();
            await pause(1800);
            current++;
          }
          let target = p.locator(sel).filter({
            has: p.getByText(title, {
              exact: true
            })
          }).first();
          if (!(await target.count())) {
            const rr = await p.locator(sel).allInnerTexts();
            const idx = rr.findIndex(t => t.trim().split('\n')[0].trim() === title);
            if (idx >= 0) target = p.locator(sel).nth(idx)
          }
          if (!await target.count()) {
            console.log(source, 'changed page', p.url().slice(-46), (await p.locator(sel).first()
            .innerText()).slice(0, 38));
            continue
          }
          let old = p.url();
          if (key === 'netease') await target.locator('.f-title').click({
            timeout: 3000
          });
          else await target.click({
            timeout: 3000
          });
          await pause(['red', 'tx'].includes(key) ? 10500 : 4200);
          let q = c.pages().at(-1);
          if (q !== p || q.url() !== old) {
            if (gate.test((await read(q)).slice(0, 180))) break;
            await detail(q, s.company, title, source);
            if (q !== p) await q.close();
            else {
              await p.goBack({
                waitUntil: 'domcontentloaded'
              });
              await pause(2200);
              current = 0
            }
          } else console.log(source, 'no direct link', (await read(p)).slice(0, 85));
        }
      } catch (e) {
        console.log(source, e.name);
        current = 0
      }
    }
  } finally {
    await c.close()
  }
}
async function main() {
  if (!process.argv[2]) throw Error('需要列表名及行号');
  choose(process.argv.slice(2).map(v => v.split(/[:_]/)[0]));
  let b = await browser();
  try {
    await parallel(process.argv.slice(2), 4, j => run(b, j))
  } finally {
    await b.close()
  }
}
if (require.main === module) main().catch(e => {
  console.error(e);
  process.exitCode = 1
});
module.exports = {
  detail
};
