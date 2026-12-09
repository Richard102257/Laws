---
draft: true
---

本项目收集各类法律法规、部门规章、案例等，并将其按照章节等信息进行了处理。

## 应用

 - [LawRefBook](https://github.com/RanKKI/LawRefBook) 是原生 iOS 应用，使用 SwiftUI 构建。

## Fork 说明（dev-site 相对上游的差异）

本分支在上游基础上做了三件事：**扩充地方政府规章采集**、**加入 Web 管理端与静态查询站**、**把反爬对抗做成可复用的策略**。`master` 保持与上游一致，所有改动都在 `dev-site`。

### 1. 采集来源（按优先级）

1. **地方站原文**（各地政府/司法局网站）：地方政府规章正文主源；
2. **司法部镜像**（`www.moj.gov.cn` 地方政府规章栏目，约 1 万条索引）：地方站失效/残缺时救回全文；
3. **国家规章库摘要**（`sousuoht.www.gov.cn`）：提供总目录与正文分块，用于发现缺失、补齐缺句；
4. **网页档案馆**：死链兜底（默认关，`LAWS_WAYBACK=1` 打开）。

> 国家法律法规数据库 `flk.npc.gov.cn` 主要用于法律/行政法规/司法解释，不系统收录地方政府规章。

### 2. 双通道抓取与 GUI 采集

同一条目先走**静态 HTTP**，被拦截再逐级升级（`scripts/lawref/fetch/strategy.py`）：

- 403/405/412/521 WAF → 带 cookie 静态 → **无头浏览器** → **有头浏览器（GUI Chromium + cookie 持久化）**；
- JS 挑战/空壳页直接上浏览器，检测到「环境与安全性检查」会自动等待刷新重试；
- 404/死链不换通道、直接换来源。

相关开关：`LAWS_BROWSER_MODE=auto|headless|headed`、`LAWS_BROWSER_PROFILE=<目录>`、`LAWS_NO_BROWSER=1`、`LAWS_WAYBACK=1`。

### 3. 新增/改动的文件

| 文件 | 作用 |
|---|---|
| `scripts/lawref/fetch/strategy.py` | 来源阶梯 × 通道阶梯、失败分类与升级路径、预算控制 |
| `scripts/lawref/fetch/browser.py` | 无头/有头渲染、cookie 持久化、挑战页重试 |
| `scripts/lawref/fetch/sources/gov_local.py` | 地方政府规章数据源：WAF 退避、浏览器兜底、档案馆兜底 |
| `scripts/lawref/fetch/sources/guide_case.py` / `jc_case.py` / `xzal_case.py` | **案例采集**（上游没有）：最高法/最高检指导性案例、安全生产行刑衔接典型案例、行政复议及司法行政指导案例 |
| `scripts/web/`（app/db/runner + static） | Web 管理端：概览、内容库、法考汇编、采集任务、设置 |
| `site/build_site.py`、`site/assets/` | 静态查询站「靛蓝文库 · 典藏版」，GitHub Actions 发布到 Pages |
| `scripts/tests/test_strategy.py` 等 | 采集策略与案例抓取单测 |

### 4. 内容扩充（相对上游）

- **地方政府规章**：从国家规章库目录出发，逐省补采正文，并收录新版/修订版；
- **指导案例**：最高法指导性案例（第 1—279 号）、最高检指导性案例（检例第 1—266 号）；
- **典型案例**：最高法「典型案例发布」栏目（279 批）、五部门安全生产行刑衔接典型案例、行政复议及司法行政指导案例等，按主题分类入库；
- **法考汇编**：觉晓法考法律汇编的大/细分组结构，并按名称匹配本地法规。

### 5. 地址

| 用途 | 地址 |
|---|---|
| **查询站（线上）** | https://richard102257.github.io/Laws/ |
| **Web 管理端（本地）** | http://127.0.0.1:8000/ （`laws serve`，默认 admin / admin123） |

查询站由 GitHub Actions 从 `dev-site` 自动构建发布；管理端直接读仓库里的 `db.sqlite3` 与各 `DLC/*/db.sqlite3`。

### 6. 使用

```sh
laws serve                    # 启动 Web 管理端（默认 127.0.0.1:8000）
laws download-local <地区>    # 采集地方政府规章（自动走上述策略）
laws organize --apply         # 整理入仓
laws db update                # 重建数据库（含「同时废止」自动失效）
laws repeals [公告文件|目录|URL...]   # 扫描废止/失效公告，比对并标记（--apply 才写库）
laws repeals --catalog        # 扫国家规章库目录，找未收录的废止/失效类公告
laws mirrors build-index --region 安徽   # 爬镜像站索引（标题→详情页）
laws mirrors search 国土资源             # 在镜像索引里查链接
laws mirrors fetch <URL|/law/...>        # 抓镜像详情页正文（静态失败走浏览器）
```

**废止/失效的处理方式**：`db update` 会解析正文里的「（同时）废止《X》」和决定里的废止名单，自动把 X 的最新版本 `valid_to` 设为该决定生效日并建立 abolishes 关系；单独的废止公告可用 `laws repeals` 补漏。已配置每日 03:30（Asia/Shanghai）自动跑 `db update` + `repeals --catalog`。

## 贡献指南

工具都在 `scripts/` 下，是一个 Python 包，命令行入口是 `laws`。在仓库根目录：

 - `make`（即 `make shell`）：交互菜单，↑↓ 选择、回车确认、Esc 返回上一级，不用记命令；每一项下面显示对应的 `laws` 命令
 - `make lint`、`make lint-fix`：检查格式、自动修复
 - `make db`：更新数据库（先本体，再全部 DLC）
 - `make serve`：启动 Web 管理端，在浏览器里采集和查看法规
 - `make test`、`make check`：运行测试、检查代码风格
 - `make setup`：安装依赖，第一次使用或 `scripts/pyproject.toml` 变化后运行

装好后可以直接用 `.venv/bin/laws <命令>`（或激活虚拟环境后用 `laws`），`laws --help` 列出全部命令。

### 手动贡献

 - 根据[法律法规模版](法律法规模版.md) 的格式，将法律法规放入 `法律法规` 文件夹下合适的位置
 - 运行 `laws lint` 检查格式（有 error 时退出码为 1）；`--diff` 列出能自动修复的改动，`--fix` 自动修复后再检查
 - 运行 `laws db update`（会自动更新 `sqlite` 内容）
 - 提交更改，并提 pr

### 自动抓取

支持从 [国家法律法规数据库](https://flk.npc.gov.cn)、[国家规章库](https://www.gov.cn/zhengce/xxgk/gjgzk/) 和 [维基文库](https://zh.wikisource.org) 抓取。

 - `laws download-all`（下载尚未收录的法律、行政法规和司法解释，`--limit N` 限制数量）
 - `laws download <名称>`（按名称下载）
 - `laws download-dlc <地区>`（下载地方性法规）
 - `laws download-gz [部门]`（从国家规章库下载部门规章）
 - `laws download-local <地区>`（从国家规章库下载地方政府规章，省级、市级都收，写法同 download-dlc）
 - `laws download-case`（下载司法部行政复议及司法行政工作指导案例）
 - `laws download-jc`（下载最高检指导性案例，检例第1—261号）
 - `laws download-guide`（下载最高法指导性案例，第1—279号）
 - `laws organize`（列出整理计划；确认后加 `--apply` 移入仓库。仓库里已有的文件不会被覆盖，有变化的会生成 diff）
 - `laws db update`
 - 提交更改，并提 pr

### Web 管理端

`laws serve` 启动一个本地网页，可以查看采集进度和法规内容、建采集任务。默认地址 http://127.0.0.1:8000/：

```sh
laws serve              # 默认 127.0.0.1:8000
laws serve --port 8010  # 端口被占用时换一个
```

首次打开用 admin / admin123 登录；初始密码可用环境变量 `LAWS_ADMIN_PASSWORD` 设置，之后可以在「设置」里改密码、加用户。

管理端直接读仓库里的 `db.sqlite3` 和各 DLC 的 `db.sqlite3`，不另存一份数据；用户、任务和设置存在 `scripts/__cache__/web.sqlite3`。任务在后台调用 `laws download-local`、`laws organize`、`laws db update` 等命令，日志实时显示，同一时间只跑一个任务。定时增量采集在「设置」里开启。

修改解析、入库逻辑后运行 `make test`；想确认对现有数据的影响，改之前和改之后各运行一次 `laws snapshot <目录>`，再 `diff -r` 两个目录。

部分地方政府网站有防火墙（返回 412/521/405）、只给 http→https 跳转桩，或正文靠 JS 渲染，第一次抓取会失败。`gov_local` 的处理：

 - 412/521/405/403：按站点暂停后重试，退避 5/15/30/60/120 秒，并读 `Retry-After`；被拦过就先访问一次首页拿 cookie。降 `-j` 到 1~2、隔一段时间重跑，还能再救回一批。
 - http→https 跳转桩：自动换 https 重下。
 - 失效页（「无效的访问地址」「页面不存在」）：记为「链接失效」，不再重试。
 - 坏响应（验证页、空壳、跳转桩）**不会进缓存**，下次重跑会重新尝试。
 - 正文靠 JS 渲染的页面可用无头浏览器兜底：`pip install -e "scripts[browser]" && playwright install chromium`，命中验证页/空壳时自动用 Chromium 取渲染后的 DOM。没装也能跑，只是这类页面按普通失败处理；`LAWS_NO_BROWSER=1` 可显式关掉。

网络问题可以用环境变量缓解：`LAWS_TLS_INSECURE=1` 跳过证书校验（地方站证书过期、链不全），`LAWS_DNS=223.5.5.5,119.29.29.29` 指定 DNS。隔一段时间用同样的命令重跑即可补采，已下载的原文走缓存，不会重复下载。

## 数据库

每个数据包有一个 `db.sqlite3`：本体在仓库根目录，DLC 在 `DLC/<名称>/db.sqlite3`。法规文件放在数据库所在目录下的 `category.folder` 里。数据库由 `laws db update` 生成和维护，表的定义在 [`scripts/lawref/db/models.py`](scripts/lawref/db/models.py)。

> 字段、`flags` 的各位、关系类型都是和 App 的约定，**只能加，不能改已有的含义**。

ID 是 UUID，存成 32 位十六进制文本（不带 `-`）。日期是 `YYYY-MM-DD` 格式的文本。

### category

一个目录一条记录。

| 列 | 说明 |
| --- | --- |
| `id` | UUID |
| `name` | 显示名，默认是目录的最后一级 |
| `folder` | 相对数据库所在目录的路径，如 `民法商法`、`部门规章/教育部`、`地方性法规/北京` |
| `isSubFolder` | 是否作为 `group` 下的子目录显示 |
| `group` | 所属分组，如 `法律法规`、`部门规章`；DLC 都是 `地方法规` |
| `order` | 排序；部门规章按国务院机构序列从 500 开始，不在序列里的部门是 599 |

### law

一个文件一条记录，同一部法规的每个版本各是一条。

| 列 | 说明 |
| --- | --- |
| `id` | UUID；update 时保留已有的 ID，只给新文件生成 |
| `level` | 层级，按顶层目录判断：`宪法`、`法律`、`行政法规`、`部门规章`、`司法解释`、`地方性法规`、`指导案例`、`案例`，其余目录都是 `法律`；文件名不带日期的记录手工维护 |
| `name` | 名称，不带「中华人民共和国」 |
| `subtitle` | 副标题，如案例的案名；手工维护 |
| `filename` | 文件名（不含 `.md`）；为空时文件名是 `name(publish)` |
| `publish` | 公布日期，取自文件名 |
| `valid_from` | 施行日期，从正文的施行条款读出；读不到、或早于公布日期（修订版沿用原施行日期）时取公布日期 |
| `valid_to` | 失效日期，由 `supersedes`、`abolishes` 关系决定；`2099-12-31` 表示有效；`1970-01-01` 表示已失效、日期未知，是手工标记，update 不改动 |
| `order` | 目录内的排序，如刑法、民法典各编；手工维护 |
| `ver` | 库里同名法规的版本数 |
| `tags` | 逗号分隔的关键词；手工维护 |
| `flags` | 见下方 [flags](#flags) |
| `category_id` | 所属目录，对应 `category.id` |

找文件时在 `category.folder` 下依次试 `filename`、`name(publish)`、`name`、`subtitle` 加上 `.md`（和 App 的 `TLaw.getNames` 一致）。

### flags

`law.flags` 是按位组合的整数，App 打开正文前根据它决定显示哪些按钮。各位和 App 的 `TLaw.Flags` 一一对应。

| 位 | 值 | 名称 | 含义 |
| --- | --- | --- | --- |
| 0 | `1` | `HISTORY` | 修订链上不止一个版本，可以看修订历史。修订链由 `supersedes` 连起来，同一条链上的各个版本都有这一位 |
| 1 | `2` | `TOC` | 正文有目录 |
| 2 | `4` | `INFO` | 正文开头有信息 |

`TOC`、`INFO` 的判断规则和 App 的 `LawContentParser` 一致（App 的单元测试会核对）：

- 逐行去掉首尾空白，跳过空行、一级标题（`# …`）和 `<!-- FORCE BREAK -->`、`<!-- TABLE END -->` 标记
- `<!-- INFO END -->` 之前剩下的任何一行都算信息
- `<!-- INFO END -->` 之后出现 `##`、`###` 等标题就有目录
- 没有 `<!-- INFO END -->` 的文件，全文都算信息，没有目录

「有相关法律」没有对应的位：实施它的规定可能在用户装了的 DLC 里，只有 App 知道，由 App 自己算。

### relationship

法规之间的关系，`source_id` 对 `target_id`，都对应 `law.id`。每次 update 清空重建，`(source_id, target_id, type)` 唯一。

| `type` | source → target | `date` |
| --- | --- | --- |
| `supersedes` | 新版本 → 同名的上一版本（按 `publish` 排序后相邻的两个版本） | source 的施行日期，也就是 target 的失效日期 |
| `abolishes` | 写明「《某法》同时废止」的法规，或者国务院废止行政法规的决定 → 被废止法规的最新版本。几部法规都写了的，取最早施行的那部；案例只是引述，不算 | source 的施行日期，也就是 target 的失效日期 |
| `amends` | 名称里有「决定」「修改」的修改决定 → 被修改的法规在决定公布前的最新版本，也就是修改前的那一版；库里只有之后的版本时指向最早的版本 | 决定的施行日期 |
| `implements` | 实施条例、实施细则、司法解释、法律解释 → 它实施或解释的法律 | 空 |

`implements` 的判断：

- 按名称：「关于适用《某法》…」「关于《某法》第 X 条的解释」「某法实施条例」等，名称里写「修改」「印发」「转发」「废止」某文件的不算
- 部门规章、行政法规、地方性法规还看第一条「根据《某法》…制定本办法」写明的立法依据。部门规章、地方性法规可以指向法律、行政法规，行政法规只能指向法律
- 同名有多个版本时，取 source 施行时已公布的最新版本，都晚于 source 的取最早的版本
- 民法典这类按编拆开的，名称里写了哪一编就指向那一编，没写的指向第一编

DLC 数据库里，`implements` 的 target 可以是本体数据库的法规（如「北京市实施《义务教育法》办法」指向本体的义务教育法），这时 `target_id` 是本体里的 ID，在 DLC 数据库里查不到。其他关系的 target 必须在本库里，`laws db check <数据库>` 和发布时会校验。

---

PS 如果你有发现某部法律不完整，有问题，或者需要新增某些，但又不会自己提 pr，你可以在提一个 issue，或者直接联系设置中我的邮箱，我会在下个版本修复或增加