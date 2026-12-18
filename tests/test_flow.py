"""Offline CLI tests. All state is redirected to fresh temporary directories."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")
PREF = [sys.executable, "-X", "utf8", "scripts/preferences.py"]
LOG = [sys.executable, "-X", "utf8", "scripts/history.py"]
CONFIG = {
    "confirmed": True,
    "directions": ["体验设计"],
    "keywords": ["UX", "交互设计"],
    "city_mode": "only",
    "cities": ["天津"],
    "companies": ["tx"],
}
ROLE = {
    "site": "tx",
    "title": "体验设计实习生",
    "score": 80,
    "reason": "参与原型设计",
    "url": "https://join.qq.com/example/1",
    "city": "天津市",
    "internship": True,
}


class Flow(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.home = Path(root.name)
        self.env = dict(
            os.environ,
            INTERN_HOME=str(self.home),
            INTERN_PYTHON=sys.executable,
            PYTHONUTF8="1",
        )

    def cli(self, cmd, *args, stdin=None, ok=True):
        res = subprocess.run(
            [*cmd, *args],
            input=stdin,
            encoding="utf8",
            env=self.env,
            cwd=BASE,
            capture_output=True,
            timeout=12,
        )
        self.assertEqual(res.returncode == 0, ok, res.stderr or res.stdout)
        return (res.stdout if ok else res.stderr).strip()

    def configure(self, **fields):
        self.cli(PREF, "save", stdin=json.dumps({**CONFIG, **fields}))

    def report(self, *roles):
        data = self.home / "test-input.json"
        data.write_text(json.dumps(roles), encoding="utf8")
        batch = self.cli(LOG, "report", str(data)).split()[0]
        return (
            batch,
            json.loads((self.home / "reports" / (batch + ".json")).read_text("utf8"))[
                "items"
            ],
        )

    def test_new_user_and_required_answers(self):
        self.assertEqual(json.loads(self.cli(PREF, "status"))["status"], "needs_setup")
        self.assertGreaterEqual(len(json.loads(self.cli(PREF, "sites"))), 16)
        self.cli(LOG, "start", ok=False)
        for name in (
            "confirmed",
            "directions",
            "keywords",
            "companies",
            "cities",
            "city_mode",
        ):
            missing = CONFIG.copy()
            missing.pop(name)
            self.cli(PREF, "save", stdin=json.dumps(missing), ok=False)
        self.assertFalse((self.home / "profile.json").exists())

    def test_invalid_edits_and_isolated_profiles(self):
        self.configure()
        for change in (
            {"companies": ["absent"]},
            {"cities": []},
            {"days": 8},
            {"confirmed": False},
            {"cookie": "x"},
        ):
            self.cli(PREF, "save", stdin=json.dumps({**CONFIG, **change}), ok=False)
        self.assertEqual(json.loads(self.cli(PREF, "status"))["profile"], CONFIG)
        self.env["INTERN_HOME"] = str(self.home / "second")
        self.assertEqual(json.loads(self.cli(PREF, "status"))["status"], "needs_setup")

    def test_custom_site_requires_selection(self):
        self.configure()
        for url in (
            "http://jobs.example.org",
            "https://localhost/",
            "https://example.org/#/?access_token=x",
            "https://user@example.org",
            "https://127.0.0.1/",
        ):
            self.cli(PREF, "add-site", "demo", "示例", url, ok=False)
        self.cli(PREF, "add-site", "demo", "示例", "https://jobs.example.org/")
        self.assertNotIn("demo", self.cli(LOG, "sites"))
        self.configure(companies=["demo"])
        self.assertEqual(json.loads(self.cli(LOG, "sites"))[0]["key"], "demo")

    def test_city_and_company_hard_filters(self):
        self.configure()
        _, items = self.report(
            {**ROLE, "site": "mi"},
            {**ROLE, "internship": False},
            {**ROLE, "city": "南京"},
            {**ROLE, "city": "苏州/天津"},
            {**ROLE, "url": ROLE["url"] + "?utm_source=demo"},
            {**ROLE, "city": "", "url": ROLE["url"] + "-unknown"},
        )
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0]["city"], "苏州/天津")
        self.assertIn("工作城市", items[1]["pending"])

    def test_preferred_city_and_remote(self):
        self.configure(city_mode="prefer")
        outside = {**ROLE, "city": "合肥", "score": 95, "url": ROLE["url"] + "-2"}
        _, items = self.report(outside, ROLE)
        self.assertEqual([item["city"] for item in items], ["天津市", "合肥"])
        self.configure(remote="allow")
        self.assertEqual(len(self.report({**outside, "remote": True})[1]), 1)
        self.configure(remote="only", city_mode="any", cities=[])
        self.assertFalse(self.report({**ROLE, "remote": False})[1])

    def test_hard_requirements_unknowns_and_dates(self):
        self.configure(
            days=3, months=4, graduation=2031, start="2030-04-01", types=["日常实习"]
        )
        for conflict in (
            {"min_days": 4},
            {"min_months": 6},
            {"eligible_years": [2030]},
            {"latest_start": "2030-03-30"},
            {"type": "暑期实习"},
        ):
            self.assertFalse(self.report({**ROLE, **conflict})[1])
        self.assertIn("届别", self.report(ROLE)[1][0]["pending"])
        self.assertFalse(
            self.report(
                {
                    **ROLE,
                    "eligible_years": [],
                    "min_days": 3,
                    "min_months": 3,
                    "type": "日常实习",
                    "latest_start": "2030-04-01",
                }
            )[1][0]["pending"]
        )

    def test_official_links_and_application_history(self):
        self.configure()
        for url in (
            "https://join.qq.com.example.org/job",
            "https://join.qq.com/detail?ticket=demo",
        ):
            path = self.home / "invalid-link.json"
            path.write_text(json.dumps([{**ROLE, "url": url}]), encoding="utf8")
            self.cli(LOG, "report", str(path), ok=False)
        self.assertFalse((self.home / "reports").exists())
        batch, _ = self.report(ROLE)
        self.cli(LOG, "mark", batch, "1", "已投")
        self.assertFalse(self.report({**ROLE, "url": ROLE["url"] + "?from=demo"})[1])
        self.cli(LOG, "mark", batch, "1", "待看")
        self.assertEqual(len(self.report(ROLE)[1]), 1)

    def test_changed_keywords_and_partial_snapshots(self):
        self.configure()
        d = self.home / "lists"
        d.mkdir()
        self.cli(LOG, "start")
        for i, reason in enumerate(["end", "partial"]):
            rows = [{"text": "UX Design Intern", "href": ROLE["url"]}]
            if i == 0:
                rows.append({"text": "工程开发", "href": ROLE["url"] + "b"})
            for company in ["tx", "mi"]:
                (d / (company + ".json")).write_text(
                    json.dumps(
                        {
                            "at": f"2099-02-0{i+1}T00:00:00Z",
                            "reason": reason,
                            "pages": 1,
                            "rows": rows,
                        }
                    ),
                    "utf8",
                )
            self.cli(LOG, "sync")
            data = json.loads((self.home / "changes.json").read_text("utf8"))
            self.assertEqual(list(data["summary"]), ["tx"])
            self.assertEqual(len(data["candidates"]), 1)
            self.assertEqual(data["candidates"][0][2], "首次收录" if i == 0 else "已见")
        ledger = json.loads((self.home / "ledger.json").read_text("utf8"))
        self.assertEqual(len(ledger["complete"]["tx"]), 2)

    @unittest.skipUnless(NODE, "requires Node")
    def test_before_browser_start(self):
        for script in ("probe", "lists", "details", "supplement"):
            command = [NODE, "scripts/" + script + ".cjs"]
            self.assertIn("NEEDS_SETUP", self.cli(command, ok=False))
        self.configure()
        for script in ("probe", "lists", "details", "supplement"):
            arg = "mi:0" if script == "details" else "mi"
            self.assertIn(
                "未选择", self.cli([NODE, "scripts/" + script + ".cjs"], arg, ok=False)
            )

    @unittest.skipUnless(NODE, "requires Node")
    def test_term_routing_and_filenames(self):
        self.configure(keywords=["UI/UX & Web"])
        result = self.cli(
            [NODE, "-e"],
            """
        const cfg=require('./scripts/settings.cjs');
        const {destination}=require('./scripts/lists.cjs');
        const word=cfg.profile.keywords[0];
        console.log(JSON.stringify([new URL(destination(cfg.sites[0],word)).searchParams.get('keyword'),
                 cfg.snapshotName('tx',word)]));
        """,
        )
        term, name = json.loads(result)
        self.assertEqual(term, "UI/UX & Web")
        self.assertRegex(name, r"^tx_[0-9a-f]{12}$")


if __name__ == "__main__":
    unittest.main()
