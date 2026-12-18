// Share profile validation and the storage location with the Python ledger.
const path = require('node:path');
const {
  spawnSync
} = require('node:child_process');
const {
  createHash
} = require('node:crypto');
const prefs = path.join(__dirname, 'preferences.py');
const python = process.env.INTERN_PYTHON || (process.platform === 'win32' ? 'python' : 'python3');
const result = spawnSync(python, ['-X', 'utf8', prefs, 'active'], {
  encoding: 'utf8',
  windowsHide: true
});
if (result.error || result.status !== 0) {
  console.error(result.stderr || 'Set INTERN_PYTHON to the Python executable.');
  process.exit(2);
}
const {
  home: out,
  sites,
  profile
} = JSON.parse(result.stdout);

function choose(keys, available = sites.map(s => s.key)) {
  const active = sites.map(s => s.key);
  const chosen = keys.length ? [...new Set(keys)] : active;
  for (const k of chosen) {
    if (!active.includes(k)) throw Error('未选择该公司 ' + k);
    if (!available.includes(k)) console.log(k, '请通过公开官网补查');
  }
  return chosen.filter(k => available.includes(k));
}

function snapshotName(key, term) {
  return term ? key + '_' + createHash('sha256').update(term).digest('hex').slice(0, 12) : key;
}

function publicURL(url) {
  try {
    const u = new URL(url);
    return u.protocol === 'https:' && !u.username && !u.password && !u.port &&
      !
      /[?&#;](?:[\w.-]*token|ticket|session(?:id)?|cookie|login|auth(?:code)?|password|secret|signature|sig|code|access_key)=/i
      .test(decodeURIComponent(u.href));
  } catch {
    return false
  }
}
module.exports = {
  out,
  sites,
  profile,
  choose,
  snapshotName,
  publicURL
};
