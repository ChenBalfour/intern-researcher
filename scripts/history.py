"""Local on-demand internship ledger. Standard library only."""

import sys, json, hashlib, re, datetime as dt
from preferences import ROOT, read, save, require_profile, catalog, public_host, check
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode
import uuid


def linkkey(url):
    def keep(query):
        return urlencode(
            sorted(
                (k, v)
                for k, v in parse_qsl(query, keep_blank_values=True)
                if not re.fullmatch(
                    r"(?i)(utm_.*|source|from|ref|track_id|recommendCode|highlightType|spm|lang)",
                    k,
                )
            )
        )

    u = urlsplit(url)
    route, _, q = u.fragment.partition("?")
    if not route.startswith("/") and not route.startswith("!/") and not q:
        route = ""
    frag = route.rstrip("/") + ("?" + keep(q) if keep(q) else "")
    return urlunsplit(
        (u.scheme.lower(), u.netloc.lower(), u.path.rstrip("/"), keep(u.query), frag)
    )


def now():
    return dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).isoformat(
        timespec="seconds"
    )


def sig(t):
    return hashlib.sha256(t.encode()).hexdigest()[:24]


def norm(t):
    return re.sub(
        r"[\s，。,.；;：:、！!()（）\-]+",
        "",
        re.sub(
            r"(?:更新于|发布时间|更新时间|发布于)?\s*20\d\d[-./]\d\d[-./]\d\d(?:\s*更新)?",
            "",
            t,
        ),
    ).lower()


def identity(source, r):
    key = source.partition("_")[0]
    t = r["text"]
    ls = t.splitlines()
    if r.get("href") and r["href"].startswith("https://"):
        return key + "/" + sig(linkkey(r["href"]))
    if key == "ks":
        parts = [ls[0], *ls[-1].strip().split("\t")[:2]]
    elif key == "mt":
        parts = t.split("岗位职责")[0].splitlines()
    elif key == "jd":
        parts = [ls[0], ls[-1]]
    elif key == "netease":
        parts = ls[:4]
    else:
        parts = ls[:3]
    return key + "/weak/" + sig(norm(" ".join(parts)))


def sync(profile):
    terms = [term.casefold() for term in profile["keywords"] + profile["directions"]]
    since = read(ROOT / "start.json", {}).get("since", "")
    ledger = read(ROOT / "ledger.json", {"seen": {}, "complete": {}, "checked": {}})
    delta = {}
    picks = []
    for f in sorted((ROOT / "lists").glob("*.json")):
        src = f.stem
        if src.partition("_")[0] not in profile["companies"]:
            continue
        d = read(f)
        if d.get("term") and d["term"] not in profile["keywords"]:
            continue
        if since and d["at"] < since:
            continue
        if ledger["checked"].get(src) == d["at"]:
            continue
        rows = [
            r
            for r in d["rows"]
            if r["text"].strip() and not r["text"].startswith("职位名称\n")
        ]
        statuses = {}
        ids = set()
        variants = {}
        for ix, r in enumerate(d["rows"]):
            if not r["text"].strip() or r["text"].startswith("职位名称\n"):
                continue
            key = identity(src, r)
            if "/weak/" in key:
                variants.setdefault(key, []).append((ix, norm(r["text"])))
        ambiguous = {key: items for key, items in variants.items() if len(items) > 1}
        for key, items in ambiguous.items():
            for ix, _ in items:
                picks.append(
                    [
                        src,
                        ix,
                        "同名待区分",
                        "核对详情编号，勿自动合并",
                        d["rows"][ix]["text"].splitlines()[0],
                        None,
                    ]
                )
        for idx, r in enumerate(d["rows"]):
            if not r["text"].strip() or r["text"].startswith("职位名称\n"):
                continue
            uid = identity(src, r)
            weak = "/weak/" in uid
            if uid in ids:
                continue
            ids.add(uid)
            prev = ledger["seen"].get(uid)
            finger = (
                sig(norm(r["text"]))
                if uid not in ambiguous
                else sig(str(sorted(t for _, t in ambiguous[uid])))
            )
            if not prev:
                label = "首次发现" if src in ledger["complete"] else "首次收录"
            elif prev["finger"] != finger:
                label = "疑似变更"
            elif (
                src in ledger["complete"]
                and uid not in ledger["complete"][src]
                and prev["last"] < ledger.get("full_at", {}).get(src, "")
            ):
                label = "再次出现"
            else:
                label = "已见"
            ledger["seen"][uid] = {
                "first": prev["first"] if prev else d["at"],
                "last": d["at"],
                "finger": finger,
                "title": r["text"].splitlines()[0],
            }
            statuses[label] = statuses.get(label, 0) + 1
            if uid not in ambiguous and any(t in r["text"].casefold() for t in terms):
                picks.append(
                    [
                        src,
                        idx,
                        label,
                        "需核对详情" if weak else "有链接",
                        r["text"].splitlines()[0],
                        r.get("href"),
                    ]
                )
        if d["reason"] == "end" and ids:
            ledger["complete"][src] = sorted(ids)
            ledger.setdefault("full_at", {})[src] = d["at"]
        ledger["checked"][src] = d["at"]
        delta[src] = {
            "status": d["reason"],
            "pages": d["pages"],
            "rows": len(rows),
            "unique": len(ids),
            "ambiguous": len(ambiguous),
            **statuses,
        }
        save(ROOT / "snapshots" / src / (re.sub("[^0-9]", "", d["at"]) + ".json"), d)
    if delta:
        save(ROOT / "ledger.json", ledger)
        changes = read(ROOT / "changes.json", {"summary": {}, "candidates": []})
        changes["summary"].update(delta)
        changes["candidates"] = [
            r for r in changes["candidates"] if r[0] not in delta
        ] + picks
        save(ROOT / "changes.json", changes)
    print(json.dumps(delta, ensure_ascii=False))


def screen(item, profile):
    """Only compare explicit hard requirements. Unknowns need a human check."""
    pending = []
    if item.get("internship") is not True:
        return None
    remote = item.get("remote")
    rule = profile.get("remote", "neutral")
    if (rule == "only" and remote is False) or (rule == "exclude" and remote is True):
        return None
    if rule in ("only", "exclude") and remote is None:
        pending.append("远程方式")
    places = [
        s.strip().removesuffix("市").casefold()
        for s in re.split(r"[/、，,;；|]", item.get("city") or "")
        if s.strip() not in ("", "未知", "待核实", "未注明", "待确认")
    ]
    local = any(c.removesuffix("市").casefold() in places for c in profile["cities"])
    allowed_remote = remote is True and rule in ("only", "allow")
    if profile["city_mode"] == "only" and not local and not allowed_remote:
        if places and "全国" not in places and "不限" not in places:
            return None
        pending.append("工作城市")
    for mine, theirs, label in [
        ("days", "min_days", "每周出勤"),
        ("months", "min_months", "连续月份"),
    ]:
        if mine in profile:
            if item.get(theirs) is None:
                pending.append(label)
            elif item[theirs] > profile[mine]:
                return None
    if "graduation" in profile:
        if item.get("eligible_years") is None:
            pending.append("届别")
        elif (
            item["eligible_years"]
            and profile["graduation"] not in item["eligible_years"]
        ):
            return None
    if "start" in profile:
        if not item.get("latest_start"):
            pending.append("到岗时间")
        elif dt.date.fromisoformat(profile["start"]) > dt.date.fromisoformat(
            item["latest_start"]
        ):
            return None
    if profile.get("types"):
        if not item.get("type"):
            pending.append("实习类型")
        elif item["type"] not in profile["types"]:
            return None
    return pending, local or allowed_remote


def report(file, profile):
    entries = read(Path(file))
    history = read(ROOT / "actions.json", [])
    states = {linkkey(a["url"]): a["status"] for a in history}
    sites = catalog()
    seen = set()
    ranked = []
    for item in entries:
        company = item["site"]
        if company not in profile["companies"]:
            continue
        site = sites[company]
        item["company"] = site["company"]
        host = public_host(item["url"])
        valid = {public_host(site["url"]), *site.get("hosts", [])}
        if site.get("list"):
            valid.add(public_host(site["list"]))
        check(host in valid, "请先核实该公司详情域名 " + host)
        check(
            item.get("title") and item.get("reason") and 0 <= item["score"] <= 100,
            "缺少岗位、理由或有效分数",
        )
        key = linkkey(item["url"])
        if key in seen or states.get(key) in ("已投", "忽略"):
            continue
        match = screen(item, profile)
        if match is None:
            continue
        pending, local = match
        item["pending"] = pending
        seen.add(key)
        ranked.append(
            (
                (
                    bool(pending and "工作城市" in pending),
                    profile["city_mode"] == "prefer" and not local,
                    -item["score"],
                    company not in profile.get("priority", []),
                ),
                item,
            )
        )
    out = [item for _, item in sorted(ranked, key=lambda pair: pair[0])]
    when = now()
    batch = when[:19].replace(":", "").replace("-", "") + "-" + uuid.uuid4().hex[:8]
    save(ROOT / "reports" / (batch + ".json"), {"at": when, "items": out})
    print(batch, len(out))
    for i, r in enumerate(out, 1):
        print(i, r["company"], r["title"], r["url"], ",".join(r["pending"]))


def main():
    cmd, *args = sys.argv[1:] or ["sites"]
    profile = require_profile()
    if cmd == "sites":
        print(
            json.dumps([catalog()[k] for k in profile["companies"]], ensure_ascii=False)
        )
    elif cmd == "start":
        t = (
            dt.datetime.now(dt.timezone.utc)
            .isoformat(timespec="milliseconds")
            .replace("+00:00", "Z")
        )
        save(ROOT / "start.json", {"since": t})
        save(ROOT / "changes.json", {"since": t, "summary": {}, "candidates": []})
    elif cmd == "sync":
        sync(profile)
    elif cmd == "report":
        report(args[0], profile)
    elif cmd == "list":
        hist = read(ROOT / "actions.json", [])
        for item in {linkkey(r["url"]): r for r in hist}.values():
            if not args or item["status"] == args[0]:
                print(json.dumps(item, ensure_ascii=False))
    elif cmd == "mark":
        batch, i, st = args
        if (
            not re.fullmatch(r"\d{8}T\d{6}(?:-[0-9a-f]{8})?", batch)
            or int(i) < 1
            or st not in ["已投", "收藏", "忽略", "待看"]
        ):
            raise ValueError("invalid action")
        entry = read(ROOT / "reports" / (batch + ".json"))["items"][int(i) - 1]
        log = read(ROOT / "actions.json", [])
        log.append({**entry, "at": now(), "status": st})
        save(ROOT / "actions.json", log)
        print(entry["title"], st)
    else:
        raise SystemExit(
            "sites | start | sync | report FILE | mark BATCH INDEX STATUS | list [STATUS]"
        )


if __name__ == "__main__":
    main()
