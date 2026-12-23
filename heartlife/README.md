# 心伴 HeartLife｜适老化健康生活与同伴互助平台

**双向同步候选版** 新增日记回收站、本人日记及计划的版本校验和同步接口。服务端需迁移至 `0004_recycled_journals`。见[协议与边界](../docs/接口约定.md#1120-双向同步接口独立候选版)。

心伴为心电健康助手提供日记、习惯计划、私人生活周报、社区、百科和挑战。用户在同一个工作台查看报告、补写当天日记、打卡和回看一周记录。独立服务还保留家庭关怀、朗读和生活助手等功能。

[打开云端工作台](https://62.234.150.104/) · [日常操作](../docs/心伴一体版.md) · [账号与数据范围](docs/心电集成.md#云端工作台登录) · [测试台账](docs/progress.md)

本模块使用独立进程、会话和 SQLite 数据库，开发时默认监听 `127.0.0.1:8010`。工作台通过单次票据打开本人生活档案，双方不直接查询对方的数据库。设备权限、波形、心电分析和实采周报由心电平台管理。社区、家庭和生活助手不能自动读取心电记录或私人周报。

本项目用于健康生活记录与科普学习，不提供疾病诊断、用药处方或急救监护。

---

## 在线使用与部署状态

- **云端**　手机和电脑各登录一次同一工作台账号。进入「发现」可阅读编辑部话题、搜索带来源的百科、参加挑战。已有历史资料按原归属保留，不按用户名自动合并。
- **本机联测**　电脑开启「手机联测」，手机扫码并核对后登录该电脑上的同一账号。工作台使用本机课程资料。详见[本机心伴与工作台](docs/心电集成.md#本机心伴与工作台)。
- **手机单机**　使用本机加密档案和离线百科，笔记只留在手机。解锁后可选择[补传到本人云端账号](../docs/手机端与安卓安装包.md#开启离线补传)。

下方快速启动用于独立开发和调试。运行完整的 1.1.19 联测环境见[工作台构建说明](docs/心电集成.md#在已有依赖的-windows-环境构建)。各端版本和验证范围见[交付状态](../docs/版本与交付状态.md#版本对照)。

## 目录结构

```text
heartlife/
├── backend/                  # FastAPI + SQLAlchemy 2 + Alembic + SQLite + FTS5
│   ├── app/                  # 模块化单体业务服务
│   ├── migrations/           # Alembic 数据库迁移脚本
│   └── tests/                # Pytest 后端单元与集成测试
├── frontend/                 # Vue 3 + TypeScript + Vite + Reka UI + Tailwind CSS v4 + ECharts
│   ├── src/                  # 适老化暖调设计系统 (theme.css)、无障碍原语与全部页面
│   ├── tests/                # Vitest 组件与适老化交互单测
│   └── e2e/                  # Playwright 多视口、200% 缩放与 @axe-core WCAG 2.2 AA 验收测试
├── deploy/
│   └── tencent-cloud/        # 腾讯云 Ubuntu 24.04 一键构建脚本、systemd 服务与 Nginx HTTPS 模板
├── scripts/                  # 数据库迁移、合成演示数据生成、统一检查与压测脚本
└── docs/                     # 腾讯云部署指南、架构、API、适老化改版审计与验收文档
```

---

## 核心适老化与产品特性

1. **温暖医疗关怀视觉与适老规格**：暖米白纸感画布（`#F8F6F0`）+ 沉稳森林绿主色（`#28664F`）+ 暖陶橙点缀（`#AD6235`），默认正文 `18px`（行高 `1.65`），所有交互控件最小触控高度 `≥ 48px`。
2. **显示偏好**：顶栏支持 **大字阅读模式**（`22px` 正文 / `56px` 热区，纯 `rem` 变量缩放），「我的 → 显示设置」支持 **高对比度模式** 与 **减少界面动态效果**；偏好仅保存在当前浏览器。
3. **严谨的数据真实性与防竞态韧性**：未记录的睡眠/活动严格显示「尚未记录」而非 `0 分钟`；社区与百科具备 `AbortController` + 请求序号防竞态保护、结构化骨架屏及失败草稿保留；高风险删除/撤销均具备二次确认弹窗。

---

## 本地快速启动（Windows PowerShell / Linux）

### 1. 安装依赖与初始化数据库

在 `heartlife` 目录下执行：

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\.venv\Scripts\python.exe scripts/migrate.py

Push-Location frontend
npm ci
Pop-Location
```

### 2. （可选）生成丰富的合成演示内容

默认不创建固定弱口令账号。本地体验演示时显式开启 `DEMO_MODE=1`：

```powershell
$env:APP_ENV="local"
$env:DEMO_MODE="1"
.\.venv\Scripts\python.exe scripts/populate_rich_demo.py
```

预置演示账号（统一密码 `DemoPass123!`，登录页支持一键填入）：
- 普通成员：`demo_alice`（林晓禾）、`demo_bob`（陈远山）、`demo_wang`、`demo_zhang`
- 社区治理员：`demo_mod`（可进入顶栏「运营」工作台）
- 科普编辑：`demo_editor`

### 3. 构建并启动同源服务（推荐）

```powershell
cd frontend
npm run build
cd ../backend
$env:APP_ENV="local"
$env:DEMO_MODE="1"
$env:ASSISTANT_ENABLED="true"
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8010
```

浏览器访问 `http://127.0.0.1:8010` 可体验独立心伴。开发调试可在 `frontend/` 运行 `npm run dev` 访问 5174 端口。以上合成账号只用于隔离的本机开发环境。停止后回到 `heartlife/` 再运行检查。

---

## 腾讯云生产部署

当前项目使用同站点 `/heartlife/` 统一部署。现有服务器升级应沿用版本清单、目录及服务配置；独立站点初装另有说明：

- **[统一部署](../docs/统一部署.md)**：当前部署方式、同一 SHA 的服务及前端、检查与回退。
- [腾讯云部署与运维指南](docs/腾讯云部署与运维指南.md)：独立站点初装、服务与 HTTPS 模板。
- 部署脚本与配置模板：[deploy/tencent-cloud/](deploy/tencent-cloud/)

---

## 自动化测试与质量门禁

```powershell
# 一键运行全套门禁（后端 Pytest + 前端 Typecheck/Vitest/Build + Playwright & Axe 无障碍 E2E）
.\.venv\Scripts\python.exe scripts/check.py --suite all
```

---

## 文档导航

- **工作台集成**　[登录、测量与周报](docs/心电集成.md) · [离线补传](docs/心电集成.md#电脑离线补传) · [云端发现内容](../docs/统一部署.md#发布云端发现页内容)
- **部署与运维**：[当前统一部署](../docs/统一部署.md) · [独立站点初装](docs/腾讯云部署与运维指南.md)
- **适老化 UI 改版文档**：[基线审计](docs/ui-audit.md) · [TDD 改版进度](docs/ui-progress.md) · [32 项验收报告](docs/ui-acceptance.md) · [素材与授权台账](docs/ui-assets.md)
- **后端与产品基础文档**：[系统架构](docs/architecture.md) · [API 契约](docs/api.md) · [架构决策 ADR-0001](docs/adr/0001-decoupled-monolith-and-stack.md) · [隐私治理与医疗边界](docs/privacy-and-moderation.md) · [百科来源核验](docs/knowledge-sources-review.md) · [基础验收矩阵](docs/acceptance.md) · [演示脚本](docs/demo.md)
