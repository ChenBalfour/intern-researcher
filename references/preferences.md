# 本地配置与报告

Python 3.9 以上。以技能目录为工作目录。默认数据位于当前系统用户的 `~/.intern-researcher`。环境变量 `INTERN_HOME` 优先，填写技能目录以外的私有绝对路径。迁移已有数据时可在默认目录的 `storage.txt` 写入原数据目录的绝对路径。不同使用者必须隔离目录。清单、偏好、报告和历史均为本机明文，避免放在共享或同步目录。

## 配置命令

- `python scripts/preferences.py status` 检查是否已配置。只在当前用户会话读取个人结果。
- `python scripts/preferences.py sites` 列出内置及本地候选公司。按公司名称映射到 key。
- `python scripts/preferences.py add-site KEY NAME URL` 只向本地清单加候选。先核实官网，使用小写字母开头的独立 key。仅当用户选择该公司后，将 key 加入 companies。删除跟踪时从 companies 和 priority 移除，保留历史。自定义站点可探测入口，列表和详情须单独复核。
- `python -X utf8 scripts/preferences.py save` 从 UTF-8 标准输入读取完整配置，也可加私有临时 JSON 文件路径。不要把用户原话拼入 shell 命令。保存会整份替换配置，先基于已有值合并，验证失败则保留旧文件。不要把整个 status 输出当 profile 保存。
- 官网确实跳转到其他招聘域名时，核实后可在本地 sites.json 的对应对象中增加 hosts 数组，内置域名和本地数组按字段覆盖。核对招聘系统中具体企业和路径，不能只看共享域名。

下例为虚构示范，不能当作用户回答。

```json
{
  "confirmed": true,
  "directions": ["交互设计"],
  "keywords": ["交互设计", "体验设计", "UX"],
  "companies": ["tx", "mi"],
  "priority": ["mi"],
  "city_mode": "prefer",
  "cities": ["南京", "苏州"],
  "remote": "neutral",
  "skills": ["Figma"],
  "exclude": ["纯平面设计"],
  "notes": "希望参与可用性测试"
}
```

confirmed 仅在用户确认后填 true。directions、keywords、companies 不能为空，不能包含重复项。city_mode 可用 only、prefer、any。only 和 prefer 需要具体 cities，any 则需明确选择不限并填空数组。remote 可省略，neutral 表示无额外处理，allow 表示明确接受异地远程，only 表示只看可远程，exclude 表示不接受远程。若只看远程且不限地域，用 any 加 only。仅在确认岗位可异地工作后填远程。

可选 graduation 填四位整数毕业年，degree 填学历，start 填最早可到岗日期 YYYY-MM-DD，days 和 months 填能满足的每周天数和连续月数上限，types 填只接受的实习类型数组。只把明确的硬限制填入结构化条件。软偏好和特殊限制写进 notes。按用户回答填写 skills、exclude，未提供就省略。避免保存可识别个人身份的信息。额外学历、方向、任务、排除项及偏好由 AI 看正文核实，脚本负责明确条件的二次检查。

## 报告输入

把已核实的候选写到个人数据目录的临时 JSON 数组。即使没有候选也可用空数组。以下为字段示范，URL 不是真实职位。

```json
[
  {
    "site": "tx",
    "title": "交互设计实习生（示例）",
    "url": "https://join.qq.com/example-not-a-job",
    "internship": true,
    "city": "南京/苏州",
    "score": 85,
    "status": "首次收录",
    "reason": "可参与原型设计与可用性测试，要求每周到岗三天。",
    "min_days": 3,
    "min_months": 3,
    "type": "日常实习",
    "remote": false
  }
]
```

必填 site、title、url、internship、score、reason。城市填规范市名，多地用斜杠分隔，未知可留空。只录入官网明确的硬要求。eligible_years 填可投毕业年份整数数组，明确不限届别填空数组，未知省略。latest_start 填最迟到岗日。type 需与用户设置的类型名称一致。未写明的字段不要猜。输出 pending 提示需要核实的条件，城市硬筛下地点未知单列。报告按城市偏好、分数和同分重点公司排序。
