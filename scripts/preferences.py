"""Manage one local profile. No network access or browser dependency."""

import argparse
import datetime as dt
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from urllib.parse import urlsplit, unquote_plus

BASE = Path(__file__).resolve().parents[1]
DEFAULT = Path.home() / ".intern-researcher"
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def storage():
    location = os.environ.get("INTERN_HOME")
    pointer = DEFAULT / "storage.txt"
    if not location and pointer.is_file():
        location = pointer.read_text("utf-8-sig").strip()
    root = Path(location).expanduser() if location else DEFAULT
    if not root.is_absolute():
        raise ValueError("INTERN_HOME 必须是绝对路径")
    root = root.resolve()
    if BASE == root or BASE in root.parents:
        raise ValueError("请将个人数据放在技能目录以外")
    return root


ROOT = storage()
PROFILE = ROOT / "profile.json"


def read(path, default=None):
    return json.loads(path.read_text("utf-8-sig")) if path.is_file() else default


def save(path, data):
    path.parent.mkdir(exist_ok=True, parents=True, mode=0o700)
    with tempfile.NamedTemporaryFile(
        "w", dir=path.parent, encoding="utf8", suffix=".writing", delete=False
    ) as tmp:
        json.dump(data, tmp, ensure_ascii=False, indent=2)
        tmp.write("\n")
    Path(tmp.name).replace(path)


def check(ok, message):
    if not ok:
        raise ValueError(message)


def domain(host):
    check(
        host
        and re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,63}", host)
        and not host.endswith((".local", ".internal", ".localhost")),
        "请提供公开官网域名",
    )
    return host


def public_host(url):
    obj = urlsplit(url)
    check(
        obj.scheme == "https"
        and obj.username is None
        and obj.port in (None, 443)
        and "\\" not in url
        and not re.search(r"\s", url)
        and not re.search(
            r"(?i)[?&#;](?:[\w.-]*token|session(?:id)?|ticket|cookie|"
            r"auth(?:code)?|password|secret|signature|sig|code|access_key)=",
            unquote_plus(url),
        ),
        "只允许不含凭据的 HTTPS 公开链接",
    )
    return domain(obj.hostname)


def catalog():
    builtin = read(BASE / "sites.json")
    custom = read(ROOT / "sites.json", [])
    merged = {s["key"]: s for s in builtin}
    for site in custom:
        key = site["key"]
        merged[key] = {**merged.get(key, {}), **site}
    for key, site in merged.items():
        check(re.fullmatch(r"[a-z][a-z0-9-]{0,39}", key), "公司代号无效")
        check(
            isinstance(site.get("company"), str) and site["company"].strip(),
            "缺少公司名",
        )
        public_host(site["url"])
        if site.get("list"):
            public_host(site["list"])
        for host in site.get("hosts", []):
            domain(host)
    return merged


def add_site(key, name, url):
    check(
        re.fullmatch(r"[a-z][a-z0-9-]{0,39}", key) and key not in catalog(),
        "请使用未占用的小写字母或数字代号，首位为字母",
    )
    check(name.strip(), "需要公司名")
    public_host(url)
    path = ROOT / "sites.json"
    save(path, read(path, []) + [{"key": key, "company": name.strip(), "url": url}])
    print("已加入本地候选清单，选择后才查岗", key)


def strings(value, name, required=False):
    check(
        isinstance(value, list)
        and (value or not required)
        and all(
            isinstance(s, str) and s.strip() == s and 0 < len(s) <= 100 for s in value
        )
        and len(set(value)) == len(value),
        f"请检查 {name}，需填写不重复的字符串数组",
    )


def validate(profile):
    check(
        isinstance(profile, dict) and profile.get("confirmed") is True,
        "先与用户确认搜索范围",
    )
    fields = {
        "directions",
        "keywords",
        "companies",
        "priority",
        "cities",
        "exclude",
        "skills",
        "types",
    }
    allowed = fields | {
        "confirmed",
        "city_mode",
        "remote",
        "graduation",
        "degree",
        "start",
        "days",
        "months",
        "notes",
    }
    check(not profile.keys() - allowed, "存在未知字段，请勿写入联系方式或完整简历")
    for field in sorted(fields):
        strings(
            profile.get(field, []),
            field,
            field in ("directions", "keywords", "companies"),
        )
    sites = catalog()
    chosen = profile["companies"]
    check(
        all(k in sites and not sites[k].get("paused") for k in chosen),
        "有未知或暂停的公司",
    )
    check(set(profile.get("priority", [])) <= set(chosen), "重点公司须在已选名单内")
    mode = profile.get("city_mode")
    check(
        mode in ("any", "prefer", "only")
        and "cities" in profile
        and bool(profile["cities"]) == (mode != "any"),
        "请选择城市和筛选方式，或明确不限城市",
    )
    check(
        profile.get("remote", "neutral") in ("neutral", "allow", "only", "exclude"),
        "远程偏好无效",
    )
    for field, low, high in (
        ("graduation", 2000, 2100),
        ("days", 1, 7),
        ("months", 1, 60),
    ):
        if field in profile:
            check(
                type(profile[field]) is int and low <= profile[field] <= high,
                f"请检查 {field}",
            )
    for field in ("notes", "degree", "start"):
        if field in profile:
            check(isinstance(profile[field], str), f"请检查 {field}")
    if "start" in profile:
        dt.date.fromisoformat(profile["start"])
    return profile


def require_profile():
    if not PROFILE.is_file():
        raise SystemExit("NEEDS_SETUP 请先确认求职方向、公司和城市")
    return validate(read(PROFILE))


def current():
    profile = require_profile()
    sites = catalog()
    return {
        "home": str(ROOT),
        "profile": profile,
        "sites": [sites[k] for k in profile["companies"]],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action", choices=["status", "sites", "save", "add-site", "active"]
    )
    parser.add_argument("values", nargs="*")
    args = parser.parse_args()
    if args.action == "sites":
        result = list(catalog().values())
    elif args.action == "add-site":
        check(len(args.values) == 3, "add-site KEY NAME URL")
        return add_site(*args.values)
    elif args.action == "save":
        check(len(args.values) <= 1, "save [FILE]，默认读取标准输入")
        value = read(Path(args.values[0])) if args.values else json.load(sys.stdin)
        save(PROFILE, validate(value))
        result = {"status": "ready", "selected": value["companies"]}
    elif args.action == "status" and not PROFILE.is_file():
        result = {"status": "needs_setup", "ask": ["方向", "公司", "城市与实习条件"]}
    else:
        result = {"status": "ready", **current()}
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError) as error:
        raise SystemExit(f"配置错误，请核对后再查岗。{error}")
