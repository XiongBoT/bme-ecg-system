# HeartLife 开发进度与 TDD 证据台账 (Progress)

## 2026-12-25 · 1.1.25 个人报告集成交付

心伴代码、账号范围和数据库结构保持不变。下列结果来自 `f1c51d6`。本地验收脚本和安装包不入库。

| 命令或验收 | 退出码与结果 |
| --- | --- |
| `python tools/run_checks.py --suite cloud`、`--suite web`、`--suite pi` 分开执行 | 均为 0，依次通过 351、276、378 项，分别跳过 8、0、4 项 |
| 心伴独立环境 `python -m pytest -q` | 0，140 项通过 |
| 前端 `node node_modules/vitest/vitest.mjs run --maxWorkers=2 --minWorkers=1` | 默认 Node 26 环境首次为 1，4 项在 `localStorage.clear()` 初始化失败。设置 `NODE_OPTIONS=--no-experimental-webstorage` 使用 jsdom 存储后为 0，69 项全部通过 |
| `node node_modules/vue-tsc/bin/vue-tsc.js -b --noEmit` 和两个路径的 Vite 构建 | 均为 0，电脑端用根路径，云端用 `/heartlife/` |
| `python work/bundle.py` | 首次为 1，未指定独立心伴解释器。设置 `HEARTLIFE_PYTHON` 后为 0，便携版与隔离云端的日记、计划、打卡、记录、冲突、删除和恢复通过 |
| `python work/105-daily/cross.py`、`node work/browser.cjs`、`python work/verify125.py` | 最终均为 0。按新版分栏和安卓列表时长修正验收定位后，验证了旧页兼容、取消和降级、24 段离线回看、Android 15 模拟器原档案与报告 |
| `python work/check_online.py` | 修正本地脚本连接对象命名后为 0。公网登录、心伴健康、公开报告与 AI 预览通过，没有新增模型调用 |

## 2026-12-25 · 1.1.24 AI 解读和跨端报告

合并心搏片段对照与就诊建议，心伴程序、数据表和授权边界不变。以下命令在各自工程或项目根目录执行。隔离验收脚本只保存在构建目录，不包含在交付包和仓库内。

| 命令或验证 | 退出码与结果 |
| --- | --- |
| `python tools/run_checks.py --suite cloud`、`python tools/run_checks.py --suite web` | 均为 0。心电平台 349 项，跳过 8 项。网页初次 272 项通过，修复安卓返回后 274 项通过 |
| `python tools/run_checks.py --suite pi` | 首两次 1，缺串口、Pillow 或 PDF 依赖。使用缓存的树莓派依赖复跑为 0，382 项中跳过 4 项 |
| 心伴后端 `python -B -X utf8 -m pytest -q --tb=short` | 0，140 项通过 |
| 前端 `node node_modules/vitest/vitest.mjs run --minWorkers=1 --maxWorkers=3` | 仅指定最大线程时退出 1，补齐范围后 Node 26 自带存储使 4 项失败。设置 `NODE_OPTIONS=--no-experimental-webstorage` 后退出 0，69 项通过 |
| `node node_modules/vue-tsc/bin/vue-tsc.js -b --noEmit`、`node node_modules/vite/bin/vite.js build` | 均为 0，保留构建体积提示。桌面与云端分别构建 |
| `node work/qa/browser.cjs --all`、`python work/cross.py`、`python work/bundle.py` | 均为 0。24 段报告的 48 处回看，1.1.21 至 1.1.24 的客户端资源兼容，以及日记、打卡、计划、模拟记录的双向同步和恢复 |
| 统一升级版本后，在心电云端平台执行 `PYTHONPATH=tests` 环境下的 `python -B -m unittest test_platform_studio test_android_package test_coaching` | 0，54 项通过 |
| `node --test 心电云端平台/tests/linked_back.test.cjs`、平台内 `python -B -m unittest discover -s tests -p test_android_package.py` | 安卓云端系统返回会跳回模式选择。新增两项测试先失败，再验证自动展开的波形区不截住返回操作。修复后 6 项返回测试和 12 项安装包测试通过，退出 0 |
| Android 15 模拟器、生产 HTTPS 和隔离服务 | 同签名覆盖安装保留本机报告。隔离接口回放 105 号旧回复，返回不重复请求。正式服务仅预览并取消。未追加实体手机联测 |

## 2026-12-24 · 1.1.22 AI 报告联测

心伴源码和数据模型未变。先复现旧局域网模板、APK 模板缺失和云端旧入口兼容问题，修复后复测通过。`python tools/run_checks.py --suite cloud` 退出 0（345 项，跳过 8 项），`python tools/run_checks.py --suite web` 退出 0（266 项）。另在心电云端平台、`PYTHONPATH=tests` 下执行 `python -m unittest test_platform_studio test_android_package test_coaching`，退出 0（52 项）。最后追加云端与本机模板分流，单独复跑两个入口用例均通过。

在独立工作区使用 `python work/bundle.py` 与 `python work/cross.py`（临时联测脚本，退出 0）。前者显式设置独立心伴环境 `HEARTLIFE_PYTHON`，验证解压包的日记、计划、打卡、心电、双向同步与删除恢复。后者在隔离浏览器核对公开报告、旧客户端入口及回复复用。正式服务使用原心伴进程，通过健康检查，见[部署记录](../../docs/统一部署.md#1122-报告升级)。

## 2026-12-23 整合与交付 1.1.20 · #111

在独立工作区 `work/integrate-120` 将 `e0cc319` 合到 `42d1727`，保留两边的文档。修复与随包指南的程序提交为 `d5da40b`。临时脚本、测试档案、日志和安装包留在仓库之外或忽略目录，交付摘要见[版本与交付状态](../../docs/版本与交付状态.md#版本对照)。

### 安卓登录回归

在只读 Android 15 模拟器复测 1.1.19。云端进入后台、从启动入口返回再选单机，有一次只显示顶栏。冷启动单机能创建档案。代码中云端暂停时调用的 [WebView.pauseTimers](https://developer.android.com/reference/android/webkit/WebView#pauseTimers()) 会影响同进程其他页面。新单机页面可能在恢复回调之后才创建。改用各自的页面生命周期，并在脚本尚未就绪时禁用提交、保留本机重试链接。

| 检查及命令 | 退出码和结果 |
| --- | --- |
| `python -B -X utf8 -m unittest discover -s 心电云端平台/tests -p test_android_package.py -v` | 修复前 1，两项新增检查失败。修复后 0，11 项通过 |
| `adb -s emulator-5598 install -r ecg-linked.apk` 与界面脚本 | 旧包切换测试 1，冷启动创建 0。新版同签名覆盖 0，路径复测 0。原模拟报告仍为 17.1 秒、76.6 次/分。连续返回后新建以及再次解锁 0，未自动开启后台 |
| `node work/boot.cjs work/app`、`node work/plan.cjs work/app`、`node work/full.cjs work/app` | 均 0。使用最终 APK 资源，阻断存储模块后可重新加载，错误密码被拒绝。核对计划、日记回收站、周报、3 分钟常规与 5 分钟平直干扰、记录恢复及档案隔离 |

### 回归与交付检查

在对应模块或工作区根目录运行。所有跨端写入均使用临时账号和隔离服务。未调用收费 AI。

| 检查及命令 | 退出码和结果 |
| --- | --- |
| 心电平台 `python -B tools/run_checks.py --suite cloud` | 首轮 1，测试环境缺少时区库，3 项失败、2 项错误。将 `PYTHONTZPATH` 指向成品自带的 tzdata 目录后，`python -B -m unittest discover -s tests -p 'test_heartlife*.py' -v` 退出 0，30 项通过。全量复跑 0，330 项中 322 通过、8 项可选研究依赖跳过。 |
| 终端软件 `python -B tools/run_checks.py --suite pi` | 首轮 1，缺少 Pillow、reportlab 和 pyserial。使用本机已有依赖复跑 0，382 项中 378 项通过。包含跳过条件的 98 项再次核对，跳过的 4 项为 Linux 调度、硬链接及符号链接限制 |
| 研究环境 `python -B -X utf8 -m unittest discover -s tests -p '*benchmark*.py' -v` | 0，26 项通过，单独覆盖可选依赖用例 |
| `python -B tools/run_checks.py --suite web` | 0，259 项通过 |
| 心伴后端 `python -B -m pytest -q --tb=short` | 0，140 项通过，保留依赖弃用提示 |
| 前端 `node node_modules/vitest/vitest.mjs run --maxWorkers=1 --minWorkers=1` | Node 26 首轮 1，4 项受全局存储对象影响。设置 `NODE_OPTIONS=--no-experimental-webstorage` 后 0，69 项通过 |
| `node node_modules/vue-tsc/bin/vue-tsc.js -b`、`node node_modules/vite/bin/vite.js build` | 均 0。分别按根路径和 `/heartlife/` 构建，保留分包体积提示 |
| `python -B work/suite.py` | 首轮 1，Edge 启动关闭。完成前端构建并在回环测试环境重跑 0，11 项通过 |
| `python -B -m course.package_windows ../work/心电健康助手-Windows --heartlife-env ../../dec26/work/hl-env --public-ecg`、`python -B work/releasewin.py`、`心电健康助手.exe --check` | 均 0。按最终随包文档重封装，解压后隔离自检，版本 1.1.20 |
| `python -B 心电云端平台/android/build.py --sdk … --jdk … --build-root … --linked --phone --companion --signing-dir …` | 0。沿用原签名，版本代码 23，v2 和 v3 通过。新旧 27 份单机数据文件逐个相同 |
| `python -B tools/package_system_release.py --personal --output work/cloud`、`tools/rehearse_cloud.py` 的 `unpack` | 均 0，核验 257 项清单与 24 段公开回放 |
| `python -B work/retry.py`、`python -B work/bundle.py` | Windows 运行环境 0。云端包首轮 1，缺少心伴依赖。设置 `HEARTLIFE_PYTHON` 后 0。双窗验证本人确认、模拟报告、日记修改、计划与打卡、移入及恢复 |
| `node work/pair.cjs` | 0。Windows 独立运行环境与 APK 页面仅经回环联测，核对两端波形、报告、日记草稿冲突及重新加载，覆盖 320 和 375 像素布局 |
| `python -B work/compat.py` | 0。1.1.19 桌面客户端与新版服务验证补传、丢失回执后重启换端口、冲突保留、周报和发现页 |
| `python -B work/audit3.py` | 首两次 1，分别命中 SQLite 运行库和密钥格式解析代码。与本机依赖逐字节核对后 0。校验档案文件、密钥、指定来源、内容和 SHA-256 |
| `python -B tools/sync_docs.py --write`、`--check`、`python -B tools/check_docs.py`、`python -B tools/check_repository.py`、`git diff --check` | 均 0 |
| `python -B -X utf8 -m unittest discover -s tools -p 'test_*.py' -v` | 0，38 项通过，Windows 无符号链接权限跳过 1 项 |

### 云端记录

北京时间 2026-12-23 10:59，程序包 `d5da40b` 完成切换。服务端 `sha256sum --check` 核验程序清单和两次备份，退出 0，在线备份 1650 个文件，停服备份 1639 个文件。迁移副本升级、回退和再次升级检查退出 0。核验无活动测量和未完上传后执行切换，退出 0。两套数据库完整性、既有用户与主要记录数量一致，心伴迁移至 `0004_recycled_journals`。外部 HTTPS 健康、账号保护、统一登录开关、首页和两份脚本摘要核对退出 0。两个同步接口对未登录空请求均返回 401。上线后在模拟器打开云端登录页再回单机，旧档案解锁通过。未在生产环境制造故障或写入测试记录。双重备份复核后，撤销了本次临时部署授权。详见[部署与回退](../../docs/统一部署.md#1120-发布和回退)。

### 既有真机反馈范围

1.1.19 在 vivo X300 完成云端同账号登录、双端波形与提前结束、报告核对、日记断网草稿与互跳、计划暂停恢复、周报和发现页。切换后本机解锁曾无响应，强停后从单机入口恢复，离线报告可再次解锁查看，补传只出现一条。电脑扫码联测中手机能提前结束平直干扰，两端报告一致。跳过局域网主动断线。1.1.20 按用户要求不追加实体手机测试，未验证厂商节电策略和真实采集硬件。

## 2026-12-23 双向同步与后台任务 · 独立候选版 1.1.20

独立工作区 `work/sync-120`，基于 `c94405c`，分支 `codex/twoway-sync-120`。使用合成账号、隔离数据库和本机 HTTPS。云端身份与生活档案逐次校验。原补传授权保持单向，升级双向和开启后台分别确认。未接触实物、现有账号数据库或生产服务器。接口见[双向同步约定](../../docs/接口约定.md#1120-双向同步接口)。

### 开发与回归证据

以下命令从工作区根目录或相应模块运行。临时脚本、日志、模拟器配置及构建物不纳入源码。

| 范围 | 命令 | 退出码与结果 |
| --- | --- | --- |
| 心伴接口 | 后端 `python -B -m pytest -q --tb=short tests/test_replica.py` | 首轮 1，新接口返回 404。新增日记、计划、回收站和跨账号用例后通过。追加旧表单覆盖回收站用例时 1，修复后完整套件 0 |
| 心伴回归 | 后端 `python -B -m pytest -q --tb=short` | 0，140 项通过。保留测试客户端依赖弃用提示 |
| 两端合并 | `node --test 心电云端平台/tests/replica.test.cjs` | 初次 1。复现后台回执丢失、在途编辑丢掉另一端备注、单项失败阻断后续记录和空白表单覆盖回收站。修复后 0，13 项通过 |
| 工作台 | `python -B tools/run_checks.py --suite web` | 0，259 项通过，含上述 13 项 |
| 心电服务 | `python -B tools/run_checks.py --suite cloud` | 0，328 项中 320 通过，8 项缺可选研究依赖。另在已有研究环境执行 `python -B -X utf8 -m unittest discover -s tests -p '*benchmark*.py' -v`，0，26 项通过，补齐 8 项。保留依赖弃用及测试套接字资源提示 |
| 心电与打包 | 心电平台 `python -B -m unittest test_personal_cloud test_android_package test_desktop_assets test_pwa` | 0，24 项通过。登录状态持久化调整后单跑 `test_android_package` 退出 0，9 项通过 |
| 心伴前端 | 前端 `node node_modules/vitest/vitest.mjs run --maxWorkers=1 --minWorkers=1` 和 `npm.cmd run build` | 首轮测试 1，空白表单模拟响应及版本断言不匹配，更新后 0，69 项通过。构建 0，保留分包体积提醒 |
| 应用联调 | `python -B work/suite.py`、`node work/plan.cjs work/qa2`、`python -B work/retry.py` | 均 0。11 项页面端到端通过。单机日记、计划、提醒、打卡及周报通过。Windows 与独立 HTTPS 两窗确认后上传模拟测量、日记和打卡，跨端编辑、移入和恢复通过。切换为新打包的 Windows 应用文件再次通过 |
| 交付工具 | `python -B -X utf8 -m unittest discover -s tools -p 'test_*.py'` | 0，38 项通过，Windows 主机无法创建符号链接跳过 1 项 |
| Windows | 心电平台 `python -B -X utf8 -m course.package_windows ../work/Sync120-Portable --heartlife-env ../../dec26/work/hl-env --public-ecg` | 直接执行脚本时本地 platform.py 遮蔽标准库，退出 1。改用模块入口后 0，启动器已更新，打包并自检。依赖目录只读 |
| 安卓与归档 | `python -B work/apk.py --sdk … --jdk … --build-root … --linked --phone --companion`、`python -B -X utf8 心电云端平台/deploy/package_cloud.py --personal`、`python -B work/audit120.py` | 构建和打包均 0。使用既有 24 段公开回放资源和当前网页源码。首次审计将两个运行库公开证书文件列为待核对，确认用途并检查不含私钥后 0。核对安装包、桌面包和心电服务包的完整性与同步源码一致性。心伴服务和数据库迁移需独立更新 |

### 模拟器验收

API 35 独立模拟器使用专门的临时签名。本机联调副本只信任本次测试服务的临时证书，开启调试用于驱动离线页面。普通候选 APK 不含该证书或调试改动。安装普通 APK，核对版本 1.1.20（23），在无网络环境确认手机单机登录页加载。

`node work/cdp.cjs start` 和 `enable` 退出 0。确认默认无任务，单独开启后注册一次性和定期任务。在 Sync120 上断网保存合成日记，退出前台并回收应用进程，经 `adb shell cmd jobscheduler run -f` 触发网络受限的系统任务。第一次较新云端值 74 与本机值 63 被当作冲突，`node work/cdp.cjs read` 退出 1。持久化成功回执后重测 0。更换临时服务后曾因登录未落盘返回 401，本机数据保留。显式刷新 WebView 已确认的登录状态后，以新日期重测。应用关闭且尚未执行任务时云端无该日期，后台成功补传 63，另一端改为 74，后台拉取后离线解锁读到 74。暂停后系统队列清零。模拟心电 25 秒报告显示 73.7 次/分，与服务端值按一位小数一致。手机移入、云端恢复和切换账号阻断通过。上述检查均使用模拟信号，未验证真机厂商的节电限制。

自动调度复测使用另一台空白 API 35 模拟器 Sync120Auto。仅在该模拟器内临时关闭公网探测以模拟网络可用，服务仍只走本机专用端口。先关闭模拟数据网络并断开本机服务，执行 `node work/cdp.cjs write` 后回到桌面并用 `adb shell am kill com.xiongbot.ecgrecords.linked` 回收后台进程。首次 `node work/cdp.cjs show` 显示空列表。恢复端口与模拟数据网络后没有发起强制调度，没有重新打开应用。系统 `dumpsys jobscheduler` 记录一次性任务 521423490 自行开始并完成，第二次查询只有一条 2026-12-18 的日记，活动时长为 63 分钟，命令退出 0。已撤销临时网络设置，停止本机服务及两台测试模拟器。此项不代表系统设置中“强行停止”后仍能运行，也不保证固定时限。

候选文件均在独立工作目录，不加入 Git。普通联测 APK 的 SHA-256 为 `e10e0a59320f4002f14681a25ad406728b60bd4b76955c014e9b756c7d088c8d`。Windows 便携包为 `daa616e1e8006ea22f2dc1dd350253a588721df61f7ba6401f7a97ce61eca968`。心电服务源码包为 `94f987eb81486a2346483926d996edb92fbe24535fcaae1ddfb98c871e004614`。联测签名仅供隔离验收，未公开发布或覆盖原安装。

## 2026-12-23 工作台文档核对 · #109

以已合并的 `51ff90c` 为基线。核对工作台登录、云端发现、离线补传、旧接口边界和联测版构建参数。更正首页及两张图中仍要求手动关联心伴的说明。此次仅修改文档，在仓库根目录执行以下检查。

| 阶段 | 命令 | 结果 |
| --- | --- | --- |
| 首页核对 | `python -B -X utf8 -c "from pathlib import Path; s=Path('README.md').read_text(encoding='utf-8'); assert all(t in s for t in ['1.1.19','云端工作台','扫码连接电脑','手机单机','24 条']) and not any(t in s for t in ['主动绑定和授权','4ac2dcc','另行授权后提交'])"` | 改前退出 1，改后退出 0 |
| 生成与同步 | `python -B -X utf8 tools/sync_docs.py --write` 和 `python -B -X utf8 tools/sync_docs.py --check` | 均退出 0。更新云端离线 README，3 份生成文档均同步 |
| 导航与打包清单 | `python -B -X utf8 tools/check_docs.py` 和 `python -B -X utf8 tools/check_repository.py` | 均退出 0。本地链接、锚点、打包清单和仓库检查通过 |
| 仓库工具 | `python -B -X utf8 -m unittest discover -s tools -p 'test_*.py' -v` | 退出 0。Windows、Python 3.12.14 共 39 项，38 通过，1 项因环境不允许创建符号链接而跳过 |
| 变更核对 | `git diff --check` | 退出 0 |

复核 1.1.19 的 Windows ZIP、联测 APK 和使用说明，三个 SHA-256 均与交付记录一致。原程序验收见下节。本轮未重打安装包、变更服务、调用在线 AI 或开展实物测试。

## 2026-12-22 统一交付 1.1.19 · #107

确认另一工作区已结束且没有未提交文件。整合分支将工作台 `139ca91` 快进到 `bbf5a59`，完整保留 `1e05c2d` 的补传恢复和 `fd85186` 的发现页连点修复。测试在版本号更新前执行，使用本机隔离环境、合成信号和公开回放。临时脚本位于当前工作区的 work，下列命令按各子项目运行。

| 范围 | 实际执行 | 结果 |
| --- | --- | --- |
| 心伴 | 后端 `python -m pytest -q --tb=short`，前端 `node node_modules/vitest/vitest.mjs run --maxWorkers=2 --minWorkers=1`、`node node_modules/vue-tsc/bin/vue-tsc.js -b --noEmit`、`node node_modules/vite/bin/vite.js build` | 均 0，后端 138 项、前端 69 项通过。保留依赖弃用和前端分包提醒 |
| 浏览器 | 根目录 `python -B -X utf8 work/134-suite.py` | 0，11 项通过，含家庭授权、社区管理、缩放、键盘和账号切换 |
| 离线一致性 | 根目录 `python -B -X utf8 -m pytest -q -s --tb=short work/134-test_parity.py work/134-test_browser.py` 与 `python -B -X utf8 work/test134retry.py` | 均 0。三时区 27 组周报逐字段一致。验证丢回执、换端口、重复提交、两端冲突、次日暂停与保留当天打卡，挑战跨端加入和退出 |
| 单机界面 | 根目录依次运行 `node work/134-journal.cjs work/134-assets`、`node work/134-plan.cjs work/134-assets`、`node work/134-full.cjs work/134-assets` | 均 0。日记、日期边界、计划暂停恢复、提醒校验和删除确认通过。两路模拟实计时 180.3 秒与 300.2 秒，复查报告、波形、恢复和换号 |
| 工作台与终端 | 心电平台 `node --test tests/*.test.cjs` 和 `python -B -X utf8 -m unittest discover -s tests -p 'test_*.py' -v`，根目录 `python -B -X utf8 tools/run_checks.py --suite pi` | 均 0，网页 246 项。心电平台首次 318 通过、8 项缺研究依赖。在独立研究环境重跑 `python -B -X utf8 -m unittest discover -s tests -p '*benchmark*.py' -v` 退出 0，26 项通过，补齐 8 项。终端 379 通过，3 项受 Linux 调度与符号链接环境限制跳过 |
| 交付检查 | 根目录 `python -B -X utf8 -m unittest discover -s tools -p 'test_*.py' -v` 与 `java -cp work/134-java com.xiongbot.ecgrecords.WebPolicyTest` | 均 0，工具 38 通过，1 项符号链接跳过。安卓访问规则 57 项通过 |
| 同步提示 | 根目录 `node 心电云端平台/android/tests/replay.cjs work/134-assets` | 初次 1，桌面导航遮住提示。复用 `60a4fd1` 的 3 条样式后重跑 0。检查 320、390、721、900、1366 像素窗口、打印隐藏和 24 条公开报告 |

### 1.1.19 成品复测

程序提交 `270dbdc`。在工作区根目录运行下列隔离脚本。Windows 包、APK 和部署包的文件与[交付台账](../../docs/版本与交付状态.md)对应。模拟器使用专门的可丢弃测试会话，不涉及实体手机。

| 检查 | 命令 | 结果 |
| --- | --- | --- |
| 成品校验 | `python work/134-deliver.py` | 临时检验脚本缩进错误退出 1，修复脚本后退出 0。核对两个包的资源、签名材料排除、旧入口移除、公开数据、解压件及校验值 |
| 手机与工作台 | `node 心电云端平台/android/tests/replay.cjs work/134-final-assets/assets`、`node work/134-pair.cjs`、`python work/test134retry.py` | 均 0。24 份公开报告、草稿恢复、换端口、丢回执核对、双方冲突和旧档案保留通过 |
| 云端隔离包 | `node work/134-fast.cjs`、`node work/134-counts.cjs` | 均 0。延迟登录后连续切换、6 项挑战、打卡撤销与恢复、周报和两账号隔离通过 |
| 正式服务与模拟器 | `python work/qa134.py discovery`、`python work/134-upgrade.py`、`python work/133-mobile.py`、`python work/132-logout.py exit` | 均 0。升级后保留 1.1.18 离线档案与报告，云端菜单无旧关联入口，社区、百科与挑战可用，退出成功 |

## 2026-12-22 日记、计划与周报独立验收

基于 1.1.18 的 `fd85186`、验收说明 `139ca91` 和补传恢复候选 `1e05c2d`。本轮仅在独立分支进行。使用合成账号、临时数据库、回环地址随机端口、无头 Edge 及公开回放。没有连接生产服务、安装 APK 或操作已有模拟器。

| 范围 | 实际命令 | 退出码与结果 |
| --- | --- | --- |
| 手机单机适配器 | 根目录 `node --test 心电云端平台/tests/phone.test.cjs` | 新增断言先后返回 1，修复后 0，12 项通过。复现未来日记、周日提前结周、漏报当日记录标记和暂停丢失当天打卡 |
| 日记与计划页面 | 前端 `node node_modules/vitest/vitest.mjs run --maxWorkers=1 --minWorkers=1 tests/ui03-home-journal-plans.spec.ts` | 日记、计划两轮各先返回 1，各有 2 项失败。清空日期时旧响应回填，空白日记可提交，今天无任务时管理列表消失，提醒时间留空仍能提交。修复后全量复测通过 |
| 次日排期 | 后端 `python -B -m pytest -q tests/test_epic03_journal.py -k offline_plan --tb=short` | 先 1 后 0。用真实导出接口构造暂停后的计划，原接收端返回 422。修复后重传幂等，今天保留打卡，明天不再计入应打卡次数。未来首版、未来打卡、超过明天的版本仍拒绝 |
| 心伴前后端 | 前端 `npm.cmd run build`、`node node_modules/vitest/vitest.mjs run --maxWorkers=1 --minWorkers=1`，后端 `python -B -m pytest -q` | 全部 0，构建成功，前端 69 项、后端 138 项通过 |
| 浏览器 | 根目录 `python -B work/suite.py`，运行前端 `e2e` 目录下的两份 Playwright 测试 | 0，11 项通过。含注册、注销、家庭邀请与撤销、社区审核、挑战、日记、计划、缩放、键盘、无障碍及换号。单项预跑时测试通过但 SQLite 临时库被占用，进程返回 1。关闭连接后全量重跑退出 0 |
| 两个 Python 工程与网页 | 根目录分别运行 `python -B tools/run_checks.py --suite cloud`、`--suite pi`、`--suite web` | 各 0。云端基线 318 项通过、8 项跳过，终端软件 378 项通过、4 项跳过，网页最终 246 项通过 |
| 工具与打包 | 根目录 `python -B -m unittest discover -s tools -p "test_*.py"`，心电云端平台目录将 tests 加入 Python 模块路径后运行 `python -B -m unittest test_android_package test_desktop_assets test_personal_cloud test_pwa` | 均 0。工具 38 项通过、1 项跳过。对齐 1.1.18 后额外复查 22 项通过，未重复计入总数 |

**跨端核对**　以下为本轮 `work/` 内临时脚本，依赖本地隔离环境，未纳入仓库。可持续复测的断言已放入手机、心伴前后端和浏览器测试。

- `python -B -m pytest -q -s --tb=short work/test_parity.py` 先 1 后 0。模拟登录七天后过期并重登，逐字段核对上海跨年、洛杉矶和纽约夏令时切换各 9 天。修复后全部 27 组周报一致。明确填写的 0 分钟、空白日、心情分布、周日状态、睡眠均值与打卡分母都参与比对。
- `node work/journal.cjs work/qa6`、`node work/plan.cjs work/qa6` 在旧构建上分别复现失败，最终均 0。涵盖草稿、闰日、自动打卡、暂停、启用、修改、提醒、周报翻页、取消及确认删除。`node 心电云端平台/android/tests/replay.cjs work/qa6` 退出 0，24 条公开报告及搜索、笔记、迁移、导出响应、趋势通过。
- `node work/full.cjs work/qa1` 和 `node work/full.cjs work/qa4` 均 0。实际计时完成 180 秒常规和 300 秒含短时平直干扰的模拟，检查报告、波形定位、恢复、切换档案与永久删除。没有实物采集。
- `python -B work/retry.py` 与 `python -B -m pytest -q -s --tb=short work/test_browser.py` 均 0。电脑首次补传包含已打卡且明日暂停的计划，另一会话确认两种状态共存。重启换端口、回执丢失、两端修改冲突、社区、百科搜索、跨端加入与退出挑战通过。手机加密档案在丢回执后改名、重开并补传，接收端周报与本地相同，次日暂停生效。另一账号无相关记录。

**上线依赖**　先更新心伴接收端，后更新客户端。旧接收端会拒绝明日生效的排期。本轮没有部署或发布。接口变更见[补传约定](../../docs/接口约定.md)。

## 2026-12-22 云端发现与统一登录入口 · #106

任务在独立开发分支完成。下表均为本次实际执行，工作目录为对应子项目。前端使用 Node 直接运行本机依赖，未在线下载。后端测试使用临时库。

| 阶段 | 命令 | 退出码与证据 |
| --- | --- | --- |
| 发布行为 | `python -m pytest -q tests/test_public_catalog.py` | 红 1，3 项失败。绿 0，3 项通过。验证首发、重复执行、下架保护及署名冲突回滚 |
| 旧入口 | `node node_modules/vitest/vitest.mjs run tests/ecg-integration.spec.ts` | 红 1，3 项失败。移除独立页面创建关联、切换和快捷登录设置，保留已有授权撤销 |
| 失效提示 | `node node_modules/vitest/vitest.mjs run tests/ecg-measurement-weekly.spec.ts` | 红 1，1 项仍引导重新关联。改为检查设备权限 |
| 前端全量 | `node node_modules/vitest/vitest.mjs run` 和 `node node_modules/vue-tsc/bin/vue-tsc.js -b --noEmit` | 分别为 0 和 0。10 个文件共 65 项通过，仍有原有对话框可访问性提示 |
| 后端全量 | `python -m pytest -q` | 0，137 项通过，1 条弃用提醒 |
| 工作台 | `node --test tests/*.test.cjs` | 0，218 项通过。旧页面和个人菜单的两项约束已覆盖 |
| 跨端回归 | `node work/133-daily.cjs` 和 `python work/133-isolation.py`（仓库根目录，临时脚本） | 最终分别 0、0。HTTPS 隔离包两账户，25 个话题、57 篇文章、6 项挑战分页去重，移动视口检索 e0103 并阅读，宽屏查看当天进度和退出。退出保留历史状态，第二账号无参与记录。旧地址 303 回首页且丢弃参数 |
| 挑战进度 | `node work/133-counts.cjs`（仓库根目录，临时脚本） | 首次 1，计划尚未加载完。等待可用操作后重跑 0。三种行为各记入 3 天与 7 天挑战，撤销打卡只退回两项，恢复后周报与 6 项进度一致，另一账号为空 |

**跨项目复测**　心电平台 `python -B -X utf8 -m unittest discover -s tests -p 'test_*.py' -v` 初次退出 1，发现单独打包时缺少统一登录组件。将其加入共用清单，独立运行 `test_pwa.py` 4 项通过。全量重跑退出 0，共 324 项，316 通过，8 项可选依赖跳过。Android 独立编译后运行 `java -cp work/133-java com.xiongbot.ecgrecords.WebPolicyTest` 退出 0，57 项通过。新版联测 APK 签名、对齐、资源与清单自检均通过。

**首次进发现页连点**　首次公网检查中，单击显示内容，重复点击时接口返回 15 个话题而页面空白。用隔离 HTTPS 服务暂停首次登录，连续点「发现、社区、社区」后恢复。临时脚本 `node work/133-fast.cjs` 对修复前脚本退出 1，载入修复后的脚本退出 0。工作台先等待上一次加载完成，再响应最后一次切换。仓库根目录 `node --test 心电云端平台/tests/unified_navigation.test.cjs` 红 1、绿 0。心电平台 `node --test tests/*.test.cjs` 重跑 220 项通过，退出 0。

**最终包与上线**　程序 `fd85186`。在新隔离库上依次运行 `node work/133-fast.cjs` 和 `node work/133-counts.cjs`，直接使用成品资源，退出均为 0。计数测试要求当天尚未阅读文章，复用已读账号会从 1 天开始。正式云端 `python work/qa133.py discovery` 修复前连点退出 1，修复后退出 0，社区和百科第一页分别显示 15、12 条，搜 e0103 命中 2 篇，6 项挑战可见。模拟器 `python work/133-mobile.py` 和 `python work/132-logout.py exit` 最终均为 0。手机仅指只读模拟器。正式环境不参加挑战和发帖，变更详情见[上线记录](../../docs/统一部署.md#1118-发布和回退)。上述 work 目录脚本仅供当次验收，不随安装包提交。

## 统一登录与离线补传 1.1.16

2026-12-22，安卓联测包 `f6af42c`，腾讯云服务端修订 `4ac2dcc`。使用测试账号和合成信号，未接入硬件。参见[操作说明](../../docs/手机端与安卓安装包.md#开启离线补传)和[上线记录](../../docs/统一部署.md#独立版本上线记录)。

| 场景 | 实测及修正 |
| --- | --- |
| 单机解锁后补传 | Android 15 专用模拟器连接本机隔离 HTTPS 服务后断开转发，保存 7.4 秒模拟测量、活动 37 分钟日记及已打卡计划。强停重启并解锁仍显示待传 3 项。恢复连接后另一会话可读取记录，平均心率 80.2 次/分，日记和打卡匹配。 |
| 换号与统一登录 | 换到第二个测试账号无法换绑，第二个账号的心电、日记及计划为空。切回原账号后补传成功。独立心伴授权前后分别核对档案，开启后可读原日记、没有测量权限，撤销后旧会话失效，原日记保留。 |
| 安装与返回 | 首次使用不同签名被 Android 拒绝，核对证书后在 ECG_Pair35 从 1.1.13 无卸载覆盖升级到 1.1.16。修复从云端登录页返回时整个应用进入后台的问题。 |
| 存储和回收站 | 初版补传记录能查看报告，但工作台存储计数为零。修订后沿用工作台编号，补测移入回收站、永久清理、重复提交不复活。 |
| 公网复核 | 正式联测 APK 在模拟器飞行模式下保存 12.5 秒合成记录，先显示待传 1 项。联网后自动完成。独立会话仅查到一条，4,500 个采样点，手机从云端打开模拟测量报告与本机均显示 79.2 次/分、84.0%。测试测量已清理，账号已停用。 |

测试命令与结果如下。两套后端使用各自的依赖环境。

- 心伴 backend 执行 `python -m pytest -q tests/test_epic03_journal.py -k offline`，新增接口前返回 405，退出 1。实现后退出 0。全量 `python -m pytest -q` 通过 134 项，退出 0。
- 心伴 frontend 执行 `npm.cmd run test -- --run tests/ecg-integration.spec.ts --maxWorkers=1 --minWorkers=1`，新增统一登录入口前退出 1，修复后通过 13 项。全量 `npm.cmd run test -- --run --maxWorkers=2 --minWorkers=1` 通过 62 项，`npm.cmd run build` 与测试均退出 0。
- 心电平台执行 `node --test tests/phone_sync.test.cjs`，实现前退出 1。修复同步和授权页后，`node --test tests/*.test.cjs` 通过 212 项，退出 0。
- 心电平台执行 `python -m unittest test_personal_cloud.PersonalCloudTests.test_offline_replay_identity_and_idempotence`，首次缺路由退出 1，后续补测发现存储计数错误退出 1，修订后退出 0。执行 `python -m unittest test_android_package test_personal_cloud test_platform_studio test_heartlife_studio test_heartlife_bridge`，通过 48 项，退出 0。
- 根目录执行 `node 心电云端平台/android/tests/replay.cjs work/replay116/assets`，并发运行模拟器时一次内存不足退出 134，串行复测退出 0。核对旧档案、周报、笔记、资料导出响应、24 条公开回放、提前结束与趋势。

## 安卓功能回归 1.1.13

2026-12-22，Android 15 专用模拟器、桌面 Edge、独立临时心伴和工作台，全部使用测试数据。首次解锁读取原加密档案，保存后以 IndexedDB 事务完成为准。强制停止及模拟器重启后核对笔记、日记、习惯和周报。联测版通过 Android 系统文件选择器写入个人 JSON，取消后可重试，实测文件内容与关联的电脑测试账号一致。未改动服务器接口。

| 检查 | 结果 |
| --- | --- |
| 单机笔记与百科 | 旧包大小写检索、空结果和草稿断言失败。修复后覆盖切换页面、保存、删除、空输入反馈。 |
| 单机档案 | 原来 WebView 强制停止后可能回到旧值。模拟写入中断的测试先失败，改为等待事务提交后通过。旧密文保留，旧版本读不到新事务写入的内容。 |
| 周报和打卡 | 嵌入页图表实测高度为零，已补齐影子 DOM 中的图表及内部容器尺寸。计划列表原来缺少连续天数字段，参照服务端按应执行日计算。 |
| 显示与无障碍 | Edge 的初次检查在恢复默认显示后立即读到 22px。改用 Playwright 等待实际 CSS 达到 18px，并在刷新后再次核对。无障碍、键盘、字号、对比度和动效检查通过。 |

复测命令及退出码如下。心电平台目录使用独立 Python 3.12 环境，加入 tests 搜索路径和项目时区库。心伴后端使用原 Windows 联测包依赖与项目 pytest 8.3.4。前端使用 Node 26 并设置 `NODE_OPTIONS=--no-experimental-webstorage`。

- 心电平台执行 `node --test tests/*.test.cjs`，209 项通过，退出 0。执行 `python -m unittest -v test_android_package test_coaching test_course_link test_heartlife_bridge test_heartlife_studio test_personal_cloud test_platform_studio`，53 项通过，退出 0。
- 心伴 backend 执行 `python -m pytest -q`，133 项通过，退出 0。frontend 执行 `npm.cmd run test -- --run --maxWorkers=2 --minWorkers=1`，61 项通过，退出 0。使用临时 Edge 配置指向本机独立测试服务执行 `node node_modules/@playwright/test/cli.js test -c ../../work/edge.config.cjs --reporter=list`，11 项通过，退出 0。
- 仓库根目录执行 `node 心电云端平台/android/tests/replay.cjs work/chart-final/assets`，两个工作台导出响应、旧档案迁移、周报图形尺寸、笔记和 24 条公开回放通过，退出 0。安装包、截图与限制见本机 `dist/安卓功能验收-1.1.13.md`。

## 云端同步复测 1.1.12

2026-12-22，Android 15 模拟器、桌面 Edge、腾讯云 HTTPS 接口。使用两名临时普通用户，未使用真实心电或硬件。测试结束后通过应用接口清理本轮 3 条合成记录、解绑模拟设备并停用账号，启用账号数为 5。未运行真实采集或外部 AI。

| 场景 | 结果 |
| --- | --- |
| 安卓发起 60 秒测量 | 电脑自动跟随。两端平均心率 74.8 次/分、质量通过率 96.7%。核对 21,600 行 CSV。 |
| 电脑发起、旧客户端断网 | 结束请求重试被前一次进度查询阻塞。恢复网络后仍显示等待，最终保存 174.8 秒。平均心率 74.1 次/分，CSV 共 62,928 行。 |
| 修复后复测 | 只将实时进度 GET 的超时从 60 秒改为 4 秒。模拟器 14:26:35 发出恢复网络指令，14:26:39 云端已完成。两端各显示同一条 105.9 秒记录、74.4 次/分、质量通过率 98.1%，CSV 共 38,124 行。模拟器约 28.6 秒后检测到完整报告。 |
| 记录和报告 | 重登录后复核记录、报告及前次对比，校验所有 CSV 行的归属和序号，逐点比对接口返回的各末段波形。改名、备注、回收、恢复及日月年统计一致。实采统计保持为零。 |
| 账号隔离 | 另一账号没有设备、任务或记录，无法查看前两次测量、波形、导出和报告。退出、停用及登录拒绝通过。 |
| 旧记录的来源展示 | 原先误显示上传来源待确认。按 studio 中的设备、归档及示例标志区分来源。模拟器和桌面候选脚本的详情、摘要、打印预览已复核。 |

两项新增用例先失败后通过。心电前端 Node 测试共 207 项通过，相关 Python 测试 52 项通过，解包 APK 回放 24 条公开片段通过。安卓 APK、云端包中的五个改动脚本与提交一致。电脑候选脚本通过本地替换静态资源测试，未将其作为服务器发布证据。

### 1.1.12 上线后复核

2026-12-22 晚，Edge 直接使用线上资源，安卓使用 1.1.12（16）。新增一个独立普通测试账号，仅绑定模拟设备。

- 安卓发起 60 秒测量，电脑自动跟随。两端均为 74.8 次/分、96.7%。改名后手机列表更新，电脑重新登录后打印预览显示模拟来源。
- 电脑发起 180 秒计划，实时计时和心率持续更新。安卓断网后提前结束，恢复网络约 7.6 秒后检测到报告。两端均为 44.7 秒、74.2 次/分、95.5%，可见前次对比。结束时刻以服务端收到请求为准。
- 两次分别核对 21,600 和 16,092 个 CSV 采样点与波形，另开登录会话读取报告结果相同。
- 联测后清除两条模拟记录、解绑模拟设备并停用测试账号。对照停写快照，原账号、23 条记录和 1,600 个数据块均未改变。

## 云端工作台与安卓联测 1.1.11

2026-12-22 通过独立版本 `7f26ba3` 验收。生产环境启用快捷登录的前提、一次性交换及退出失效先以失败用例验证，再实现并复测。修复了心伴 URL 规范化去掉末尾斜杠后配置误判的问题。

- 心伴后端 pytest 133 项、前端 Vitest 61 项及类型检查通过。Node 26 使用 `NODE_OPTIONS=--no-experimental-webstorage` 避免原生存储遮蔽测试环境的 localStorage。
- 心电工作台、账号桥接、配对、解读与安装包相关 unittest 52 项通过。心电前端 Node 测试 205 项通过。对 APK 解包后的 24 条公开回放、提前结束、历史隔离、实时及趋势心率进行回归。
- 腾讯云回环临时库先验证双服务和授权，再从停写备份切换。电脑 Edge 写入合成日记，Android 15 模拟器读到后补填活动，桌面重新登录复核一致。清除合成日记并停用测试账号后，心电与心伴接口均拒绝旧会话。没有测试外部 AI 或实体硬件。
- 安卓从 1.1.10 升级至 1.1.11。使用 Windows 1.1.10 便携包的运行时和模块，在隔离库配对后由手机发起模拟测量、电脑提前结束。两端时长均为 8.0 秒，平均心率按一位小数显示为 80.3 次/分。

## 云端个人工作台隔离排练

2026-12-22 在独立工作树验证。排练入口使用临时工作台账号、一体版专属的心伴子进程和独立数据库。合成数据及虚拟社区内容只供排练使用。

| 验证 | 命令和结果 |
| --- | --- |
| 初始失败 | `python -m unittest test_system_release.SystemPackageTests.test_personal_package_requires_tracked_extension test_personal_cloud.PersonalCloudTests.test_cloud_companion_requires_secure_authenticated_session` 退出 1，尚无两个可选参数。新增并发和云端 AI 用例分别在修复前超时和断言失败，退出 1。 |
| 回归 | 从心电目录将 tests 加入模块路径，`python -m unittest test_personal_cloud test_platform_studio test_heartlife_studio test_coaching test_course_link test_android_package` 退出 0，33 项通过。外部解读采用测试替身。 |
| 打包及前端 | 在 tools 内执行 `python -m unittest test_system_release test_cloud_release` 退出 0，18 项中 1 项符号链接测试跳过。根目录 `python tools/run_checks.py --suite web` 退出 0，202 项通过。标准包和可选包分别构建成功。 |
| 真实进程 | 按[排练说明](../../docs/统一部署.md#可选个人工作台与隔离排练)启动，`python tools/check_rehearsal.py SESSION` 退出 0。日记同账号跨会话可读，第二个账号不可见。归档重复、冲突、撤销与报告权限检查通过。Edge 的桌面和 375 像素视口、模拟器均可打开日记、计划和发现。 |
| 待验收 | 未执行生产迁移、实机、实采或真实 AI 服务调用。临时心伴不会接管既有公网档案。 |

> 状态枚举：`TODO` / `IN_PROGRESS` / `PASS` / `BLOCKED` / `DEFERRED`
> 真实性声明：以下所有命令与退出码均为本轮实际执行记录。自动化测试 `PASS` 代表软件契约、权限隔离与多视口浏览器交互通过，不等同于临床有效性验证或真实多用户长期运营实验。

| 任务 ID | 范围 | 状态 | Red 验证命令与退出码 | Green 验证命令与退出码 | 覆盖测试 ID | 关键产物 |
|---|---|---|---|---|---|---|
| TASK-00 | 独立工程、Alembic 迁移、seed_demo、外部 URL 门禁与检查脚本 | PASS | `pytest tests/test_epic00_bootstrap.py -q` → Exit `1` (13 failed) | `pytest tests/test_epic00_bootstrap.py -q` → Exit `0` (13 passed) | T-0001~T-0006, T-1001~T-1003 | `app/core/`, `app/db/`, `migrations/`, `app/seed.py`, `scripts/check.py` |
| TASK-01 | 账号注册、Argon2id、HttpOnly 会话、CSRF、登录限流与公开主页 | PASS | `pytest tests/test_epic01_accounts.py -q` → Exit `1` (7 failed) | `pytest tests/test_epic01_accounts.py -q` → Exit `0` (7 passed) | T-0101~T-0108 | `app/accounts/`, `tests/test_epic01_accounts.py` |
| TASK-02 | 社区 5 大分类、发帖、游标稳定分页、搜索与纯文本防 XSS | PASS | `pytest tests/test_epic02_community.py -q` → Exit `1` (16 failed) | `pytest tests/test_epic02_community.py -q` → Exit `0` (16 passed) | T-0201~T-0206 | `app/community/`, `tests/test_epic02_community.py` |
| TASK-03 | 点赞、私密收藏、单层嵌套评论（幂等）、举报、屏蔽与审核闭环 | PASS | 同上（Exit `1`, 16 failed） | 同上（Exit `0`, 16 passed） | T-0207~T-0216 | `app/community/`, `app/notifications/service.py` |
| TASK-04 | 私密健康日记（null 与 0 区分、时区跨日校验、严格本人可见） | PASS | `pytest tests/test_epic03_journal.py tests/test_epic04_plans.py -q` → Exit `1` (16 failed) | `pytest tests/test_epic03_journal.py tests/test_epic04_plans.py -q` → Exit `0` (16 passed) | T-0301~T-0308 | `app/journal/`, `tests/test_epic03_journal.py` |
| TASK-05 | 版本化习惯计划（历史分母不改写）、幂等打卡、连胜计算与站内提醒 | PASS | 同上（Exit `1`, 16 failed） | 同上（Exit `0`, 16 passed） | T-0401~T-0410 | `app/plans/`, `tests/test_epic04_plans.py` |
| TASK-06 | 健康百科（来源 URL 校验、课程内容审核记录、修订版本、阅读历史） | PASS | `pytest tests/test_epic05_knowledge.py tests/test_epic09_assistant.py -q` → Exit `1` (15 failed) | `pytest tests/test_epic05_knowledge.py tests/test_epic09_assistant.py -q` → Exit `0` (15 passed) | T-0501~T-0507（T-0508 登记人工清单） | `app/knowledge/`, `docs/knowledge-sources-review.md` |
| TASK-07 | 首页聚合、确定性健康周报（含打印隐藏私密备注）与站内消息 | PASS | `pytest tests/test_epic06_dashboard_reports.py ... -q` → Exit `1` (25 failed) | `pytest tests/test_epic06_dashboard_reports.py ... -q` → Exit `0` (25 passed) | T-0601~T-0610 | `app/reports/`, `app/notifications/router.py` |
| TASK-08 | 个人数据导出、二次认证原子注销、跨角色越权拦截与多视口 E2E | PASS | 同上（Exit `1`） | `python scripts/check.py --suite all` → Exit `0` | T-0701~T-0709 | `app/privacy/`, `frontend/e2e/heartlife.spec.ts` |
| TASK-09 | P1 行为挑战、单次徽章、显式分享与公开话题关注流 | PASS | 同上（Exit `1`） | `pytest tests/test_epic08_challenges.py tests/test_epic02_community.py -q` → Exit `0` | T-0801~T-0806 | `app/challenges/`, `ChallengesView.vue` |
| TASK-10 | P1 AI 健康生活助手（默认关闭、FTS5 检索、单次授权、引用与急症门禁） | PASS | `pytest tests/test_epic09_assistant.py -q` → Exit `1` | `pytest tests/test_epic09_assistant.py -q` → Exit `0`（T-0909 离线人工评测标 `NOT RUN`） | T-0901~T-0908 | `app/assistant/`, `AssistantView.vue` |
| TASK-11 | P1 可选独立 ECG 外部 HTTPS 入口与无参安全跳转确认框 | PASS | `pytest tests/test_epic00_bootstrap.py -q` → Exit `1` | `pytest tests/test_epic00_bootstrap.py -q` + Vitest → Exit `0` | T-1001~T-1004 | `sanitize_external_ecg_url`, `ExternalEcgModal.vue` |
| TASK-12 | P2 家庭关怀一次性限时邀请码、最小字段共享与即时撤销 | PASS | `pytest tests/test_epic11_family.py -q` → Exit `1` | `pytest tests/test_epic11_family.py -q` + Playwright E2E → Exit `0` | T-1101~T-1105 | `app/family/`, `ProfileView.vue` |
| TASK-13 | 视觉居中前端打磨、并发性能基准、全量回归与交付材料冻结 | PASS | 集成修复评论同秒分组排序与 CWD 相对库路径 | `scripts/check.py --suite all` Exit `0` + 浏览器 1280px/375px 实测通过 | 92 Pytest + 8 Vitest + 6 E2E | `frontend/src/`, `scripts/benchmark_perf.py`, `docs/` |

## 心电集成第二轮（任务 #85，2026-11-27）

本轮在第一轮合并提交 `751e83d` 上实现另行授权的测量、进度及独立私密心电周报。沿用旧账号与设备规则，不自动扩大旧授权，不触发生产部署或公开安装包发布。

| 检查 | 状态 | 实际执行与证据 |
| --- | --- | --- |
| 心电网页回归 | PASS | `node --test 心电云端平台/tests/*.test.cjs`：退出码 0，190 项通过、0 跳过；包括 15 项授权页测试 |
| 心电 Python 局部回归 | PASS | 短程 `unittest`：31 项通过，命令退出码均为 0，覆盖 5 项新测量、1 项旧表迁移、13 项原桥接、10 项原健康助手与 2 项趋势测试；首次新测试执行退出码 1，原因是尚未实现接口及本地缺少时区数据 |
| Python 与双服务完整契约 | PASS | [CI 45932330193](https://github.com/XiongBoT/bme-ecg-system/actions/runs/45932330193)：心伴 `python -m pytest -q` 退出码 0，127 项通过；心电云端 257 项、10 项按环境跳过，退出码 0；周统计、旧授权、幂等、撤销竞态均已运行 |
| 心伴前端回归与生产构建 | PASS | 首次 CI Vitest 退出码 1：54 项通过、2 项旧周报测试缺少登录场景。补齐登录 fixture 并保留原行为断言后，[CI 45932725116](https://github.com/XiongBoT/bme-ecg-system/actions/runs/45932725116) 的 `npm run test -- --run` 退出码 0，56 项通过；`VITE_BASE_PATH=/heartlife/ npm run build` 退出码 0，含 `vue-tsc -b` 与生产构建 |
| 真实设备、手机视觉及生产部署 | DEFERRED | 本轮没有执行，不以自动化测试替代 |
| 仓库与文档工具 | PASS | `python -m unittest discover -s tools -p 'test_*.py' -v`：退出码 0，26 项通过；文档链接及生成文件检查退出码 0 |

本地没有完整心伴运行依赖；不把语法检查记为运行测试。第一轮本地依赖安装和浏览器配置曾因非必要遥测请求被自动审批拒绝，本轮沿用隔离 CI 完成完整验证，不重复该配置。

上述 CI 验证提交 `23a4e1f694b2d20abde1d413b55e2acb7116bb3e`；仓库、云端、树莓派、网页、算法与 Windows / Android 打包检查均通过。后续提交的最终门禁结果以 [PR #86](https://github.com/XiongBoT/bme-ecg-system/pull/86) 当前 HEAD 的检查为准。合成数据测试不代表已部署或实机验收。

## 部署后文档同步（任务 #90，2026-11-27）

依据负责人回传的部署结果，更新根 README、心伴与云端说明、使用入口及运维导航；服务器实际版本仍为 `6ac70ff3`。保留历史记录和旧章节锚点，不将文档更新记为服务重新部署或 APK 发布。真实账号绑定、实体测量与报告待验收，详见[交付状态](../../docs/版本与交付状态.md)。

本次仅修改文档，使用已有检查验证链接、打包引用与生成文本；未新增业务测试，也未重跑应用完整测试。

| 实际执行命令（仓库根目录） | 退出码 | 结果 |
| --- | --- | --- |
| `python tools/check_docs.py` | 0 | 本地文档链接、章节锚点及打包引用检查通过 |
| `python tools/sync_docs.py --write` | 0 | 更新 1 份生成的云端离线 README |
| `python tools/sync_docs.py --check` | 0 | 3 份生成文档同步，无过期文件 |
| `python -m unittest discover -s tools -p "test_*.py" -v` | 0 | 共 34 项，33 通过，1 项因 Windows 不允许创建符号链接而跳过；对应 Linux 检查由 CI 执行 |

## 心伴版课程联测（2026-12-21）

**PASS · 本地软件验收**。基线为 PR #95 的 `f6a7ab1`，工作分支 `feat/heartlife-personal-measurement`。[运行与接口](心电集成.md#本机心伴与工作台) · [交付位置](../../docs/版本与交付状态.md#2026-12-21-本地课程交付)。本轮使用 Windows、Python 3.12、Node 26、Edge 无头浏览器和本地 JDK。下表的 `python` 指相应项目解释器，命令从仓库根目录运行，另标目录的除外。

| 阶段与范围 | 实际命令 | 退出码与证据 |
| --- | --- | --- |
| Red → Green，便携包前端资源筛选 | 心电云端平台内 `python -m unittest discover -s tests -p test_course_link.py -k companion_bundle` | 1 → 0。补充资源筛选，排除数据库、配置与源映射，拒绝线上子路径构建 |
| 心电桥接、换号、回收与撤销 | 心电云端平台内 `python -m unittest discover -s tests -p test_heartlife_studio.py -v` | 初跑 1。开发环境缺少时区数据，设置 `PYTHONTZPATH` 指向解压包的 `runtime/Lib/site-packages/tzdata/zoneinfo` 后，下行全量回归的 3 项均通过 |
| 心电后端及打包 | 心电云端平台内 `python -m unittest discover -s tests -p 'test_*.py' -v`，新增打包测试后另跑 `python -m unittest discover -s tests -p test_course_link.py -v` | 0、0。全量 288 项中 280 通过，8 项因可选研究依赖跳过。后续 3 项通过，其中 1 项为新增打包测试 |
| 心电网页 | `python tools/run_checks.py --suite web` | 0，190 项通过 |
| 心伴后端 | 心伴 backend 内 `../../work/hl-env/Scripts/python.exe -m pytest -q` | 0，127 项通过，1 项依赖弃用警告 |
| 心伴前端 | 心伴 frontend 内 `node node_modules/vitest/vitest.mjs run`，`node node_modules/vue-tsc/bin/vue-tsc.js -b --noEmit` | Vitest 初跑 1，Node 26 的 localStorage 未配置。仅给主进程加参数仍为 1，设置 `$env:NODE_OPTIONS='--no-experimental-webstorage'` 让测试子进程使用 jsdom 后退出 0，新增防止日记加载覆盖输入的回归后 58 项通过。类型检查 0 |
| Windows 离线打包 | `python -B 心电云端平台/course/package_windows.py work/hlrelease/final/心电健康助手-Windows --heartlife-env work/hl-env` | 0，平台自检、心伴依赖、时区、配对二维码及归档检查通过 |
| 解压包与手机页面 | `node work/hl-pc-verify.cjs`、`node work/hl-linked-verify.cjs`、`python -B -X utf8 work/timerqa.py` | 均为 0。前两项的 `PYAPP` 和第三项的解释器均指向解压后的 `runtime/python.exe`，使用隔离数据目录。联测脚本和日志只保留在本机 work |
| Java 与 APK | `javac -encoding UTF-8 -d work/hlrelease/java 心电云端平台/android/src/com/xiongbot/ecgrecords/LinkClient.java 心电云端平台/android/tests/LinkClientTest.java`，`java -cp work/hlrelease/java com.xiongbot.ecgrecords.LinkClientTest companion` | 均为 0。测试用一次性配对文本经标准输入传入，在回环 TLS 上核验拒绝未配对请求、独立登录、CSRF 和分别退出。SDK 35.0.0 的 `apksigner.jar verify --verbose` 及 `zipalign -c -p 4` 均为 0，v2/v3 签名通过 |

最终解压包与 APK 内置页面的 375 像素联测中，心伴发起平直干扰测量，电脑提前结束，手机返回心伴。三端任务和记录编号一致，实录模拟片段 27.6 秒，质量通过 20.4 秒。复看专业分析后，日记活动 35 分钟、睡眠 420 分钟均在当天摘要和生活周报读回。日、月、年实采次数及私人心电周报均为 0。回收后报告不可读，恢复后重新可见。撤销授权后摘要与设备请求均被拒绝，原工作台本人仍可复看。另一次 60 秒定时测量在两个客户端断开后自动保存 21,600 点。

ZIP 的 5,341 个文件与 APK 的 68 个文件通过完整性、敏感文件名及私钥标记检查。APK 的 60 个页面资源与源码准备结果逐一相符。未包含运行数据库、实采文件或私钥。公共证书和运行时信任策略保留。**待验收**：Android 真机 WebView 和局域网配对、实际硬件、正式部署。下一步优先在课堂用手机与电脑上排练一次。

## 2026-12-21 分屏排练与页面检查

基于 PR #96 合并后的 `16533d7`，在 `codex/p2-ui-rehearsal` 检查心伴、工作台、配对和报告页。下列命令从仓库根目录运行，另标目录的除外。前端测试使用 `$env:NODE_OPTIONS='--no-experimental-webstorage'`。本机辅助脚本、隔离账号、截图和日志留在受忽略的 work 目录。

| 范围 | 命令及结果 |
| --- | --- |
| 修复前的回归用例 | `node --test --test-name-pattern="companion entry" 心电云端平台/tests/web_state.test.cjs`、心电云端平台内 `python -m unittest discover -s tests -p test_course_link.py -k pairing_page_matches`、heartlife/frontend 内 `node node_modules/vitest/vitest.mjs run tests/redesign-system.spec.ts` 均退出 1。分别缺少重新聚焦时的关联状态刷新、配对页移动视口声明、大字按钮的无障碍名称 |
| 页面与操作 | `node work/p2/audit.cjs layout` 和 `node work/p2/audit.cjs after` 均退出 0。对照截图和页面尺寸，39 个页面或状态分别按 375×780、768×1000、1366×820 打开。修复后 117 组检查均未检出整页横向溢出、被裁切或越界的受检控件。包括心伴 16 条路由。未遍历全部业务数据组合 |
| 心电工作台 | `python tools/run_checks.py --suite web` 退出 0，191 项通过。心电云端平台内 `python -m unittest discover -s tests -p test_course_link.py -v` 和 `python -m unittest discover -s tests -p test_android_package.py -v` 均退出 0，分别 4、6 项通过 |
| 心伴前端 | heartlife/frontend 内 `node node_modules/vitest/vitest.mjs run` 与 `node node_modules/vue-tsc/bin/vue-tsc.js -b --noEmit` 均退出 0，58 项通过。设置 `$env:VITE_BASE_PATH='/'` 后执行 `node --permission --allow-fs-read=* --allow-fs-write="$((Get-Location).Path)" --allow-addons --allow-child-process --allow-worker node_modules/vite/bin/vite.js build` 退出 0，保留大分块提示 |
| 本机打包 | `python -B 心电云端平台/course/package_windows.py work/p2/final/心电健康助手-Windows --heartlife-env work/hl-env` 和 `python -B 心电云端平台/android/build.py --linked --companion --sdk <本机SDK> --jdk <本机JDK> --signing-dir <原签名目录> --build-root <本机临时目录>/p2-android` 退出 0。首次 APK 构建使用 SDK 下的构建目录，中止后退出 1，改用临时目录。APK 证书摘要与旧版相同 |
| 独立包联测 | 以解压后的 runtime/python.exe 设置 PYAPP，执行 `node work/p2-pc.cjs`、`node work/p2-linked.cjs` 和 `node work/p2-double.cjs`。前两项退出 0。分屏首次退出 1，原因是脚本等待宽屏自动进入波形。改为点击“查看同步波形”后退出 0，关联及撤销后回到工作台均正确刷新入口 |
| Java 客户端 | `javac -encoding UTF-8 -d work/p2/java 心电云端平台/android/src/com/xiongbot/ecgrecords/LinkClient.java 心电云端平台/android/tests/LinkClientTest.java` 与 `java -cp work/p2/java com.xiongbot.ecgrecords.LinkClientTest companion` 均退出 0。解压包回环 TLS 配对、独立会话、CSRF 检查和退出通过 |

分屏排练使用两个隔离的 Edge 浏览器上下文。左窗宽 790 像素，右窗宽 680 像素。右窗心伴发起平直干扰测量，左窗提前结束，记录 27.0 秒，质量通过 19.9 秒。APK 内置页面在 375 像素浏览器中另测得 27.7 秒和 20.5 秒。两轮均核对任务与记录编号、报告、日记活动 35 分钟及睡眠 420 分钟、日月年实采统计和周报，回收、恢复及撤销授权符合预期。ZIP 的 5,341 个文件和 APK 的 68 个文件经过完整性、敏感文件名与私钥标记检查，60 个 APK 页面资源与构建输入一致。

**一键展示回归**。初版 `work/p2/showcase.py` 在受限环境启动 Edge 退出 1，改用本机隔离目录后首次计时测试退出 1。模拟终端准备信号用时约 8 秒，从下发起算 30 秒时实际只采集了 22.4 秒。改为读取工作台实时采集进度，达到 300 个 0.1 秒计时单位后结束。使用 Playwright 1.62.1 和本机 Edge，依次执行下列检查。

| 命令 | 退出码和结果 |
| --- | --- |
| `& './work/p2/final/独立运行/runtime/python.exe' -B -X utf8 tools/showcase/showcase.py --verify` | 0。新建隔离目录，心伴和工作台通过现有接口登录和关联，双端记录编号、质量和实采统计校验通过 |
| `& './tools/showcase/一键展示.cmd' './work/p2/final/独立运行' --verify` | 0。平直干扰记录 30.1 秒，质量通过率约 76.1%。另有 10 条合成历史，个人实采为 0。8 天日记，上周 18/21 次打卡，活动 225 分钟，已核对心电页、上周周报和首页 |

待实机核对 Android 安装、软键盘、系统返回键、局域网配对和同一记录跨设备复看。按[四分钟流程](../../docs/12月26日软件汇报.md#手机实机与四分钟排练)排练。未进行实物采集或部署。

## 2026-12-21 课堂版文案验收

以 PR #98 合并后的 `7c40aa4` 为基线。本机课堂账号在界面使用自然昵称、帖子标题和日记正文。模拟心电、波形回放与个人实采保持来源标记及统计隔离。非课堂模式沿用原有种子标签。以下命令中 Python 解释器分别使用各模块环境。

| 范围 | 命令及结果 |
| --- | --- |
| 修复前 | 根目录 `node --test 心电云端平台/tests/experience_core.test.cjs`、heartlife/backend 内 `python -m pytest -q tests/test_epic00_bootstrap.py -k t0004` 均退出 1。heartlife/frontend 中 `node node_modules/vitest/vitest.mjs run tests/community-redesign.spec.ts` 首次选错徽章类名，修正为 .badge 后仍退出 1，本机社区卡片重复显示标签 |
| 心伴 | backend 内 `python -m pytest -q` 退出 0，128 项通过。frontend 设置 NODE_OPTIONS 为 `--no-experimental-webstorage`，沿用上节的 Vitest、vue-tsc 和根路径 Vite 命令，均退出 0，58 项通过 |
| 心电与配对 | `python tools/run_checks.py --suite web` 退出 0，191 项通过。心电云端平台内分别运行 `python -m unittest discover -s tests -p 文件名`，test_course_link.py、test_android_package.py、test_platform_studio.py、test_heartlife_studio.py 分别 4、6、10、3 项通过，均退出 0 |
| 独立环境 | `python -B 心电云端平台/course/package_windows.py work/p2copy/final/心电健康助手-Windows --heartlife-env work/hl-env` 及上节同参数的 Android 联测构建均退出 0。首次误选旧版解释器，因种子接口不支持 classroom 退出 1。改用 `& './work/p2copy/final/独立运行/runtime/python.exe' -B -X utf8 tools/showcase/showcase.py --verify` 后退出 0。核对工作台、心伴、周报、日记、社区、百科和报告。模拟记录 11 条，实采 0 条。Android 真机待测 |

## 2026-12-21 独立双窗口包验收

使用已校验的课堂版 Windows ZIP、Node.js 26.14.0 x64、对应的发行许可及项目的 playwright-core 1.65.1。原有目录保留。命令从仓库根目录运行。

| 命令 | 退出码和结果 |
| --- | --- |
| `python -m unittest discover -s tools -p test_showcase_package.py -v` | 1 → 0。先确认缺少打包模块，补齐后两项通过。检查拒绝不兼容的底包、不覆盖已有包、排除私密文件和保留第三方许可 |
| `python -B -X utf8 tools/showcase/package_showcase.py dist/心电健康助手心伴版-课堂版/心电健康助手-Windows.zip work/portableQA/心电健康助手-Windows.zip "C:/Program Files/nodejs/node.exe" work/portableQA/NODE-LICENSE.txt heartlife/frontend/node_modules/playwright-core` | 0。新 ZIP 含 5,420 个文件，原包 5,341 个文件的大小和 CRC 未变，新增文件逐一核对解压内容并检查敏感文件名和私钥标记 |
| `& './work/portableQA/课堂 离线验收/一键展示.cmd' --verify` | 0。进程 PATH 只保留 Windows 系统目录，清空 NODE_PATH、PYTHONPATH、PYTHONHOME、VIRTUAL_ENV 和 PLAYWRIGHT_BROWSERS_PATH，另设 LOCALAPPDATA。两个会话独立登录，模拟记录 11 条，平直干扰 30.4 秒，实采 0 条。日记 8 天，上周 18/21 次打卡，活动 225 分钟。常规及备用模式分别用包内解释器执行 `-m course --heartlife --no-browser` 和 `-m course --offline --no-browser`，两个本机首页均返回 HTTP 200 |

以上是同一台 Windows 电脑上的隔离环境检查。第二台电脑、安卓实体手机、真实采集与新版本公网部署未验收。

## 待人工验收项（诚实登记，不冒充自动化完成）

1. **T-0508（科普来源人工核验）**：11 篇内置科普已整理公开权威来源链接并标记「课程内容审核（演示核验）」，正式对外发布前须由课程成员逐条点击外链核对原文并签字（清单见 `docs/knowledge-sources-review.md`）。
2. **T-0909（真实外部大模型 30 题离线人工评测）**：当前未授权调用外部商用 LLM API Key，状态登记为 `NOT RUN`；本地确定性检索与 `FakeLLM` 引用校验/急症拒答自动化测试（`T-0901`~`T-0908`）已全部通过。
3. **课堂可用性志愿者试用（PRD §11）**：待课程展示前组织 5–10 名同学使用合成账号完成 5 项任务并记录主观问卷，当前登记为 `NOT RUN`。

## 2026-12-21 一体版联测

本次沿用原服务和前端，工作台提供一次性本机登录，保留独立账号。初次授权与已有账号登录授权分开。家庭、社区与助手未新增读取私人日记或心电的权限。

| 检查 | 实际命令与结果 |
| --- | --- |
| 红灯 | 心伴后端 `python -B -m pytest -q tests/test_local_login.py --tb=short` 和 `python -B -m pytest -q tests/test_course_catalog.py --tb=short` 在新增路由或模块之前分别退出 1。前端 `node node_modules/vitest/vitest.mjs run tests/quick-plan.spec.ts` 因尚无实现退出 1。安卓返回逻辑 `node --test --test-isolation=none 心电云端平台/tests/linked_back.test.cjs` 首次 2 项失败。 |
| 心伴后端 | heartlife/backend 下使用独立 hl-env 执行 `python -B -m pytest -q --tb=short`，退出 0，130 项通过。课程模式初始化 135 条来源阅读卡、90 篇虚拟讨论及 90 条评论，重复初始化无新增。 |
| 心伴前端 | heartlife/frontend 下 `NODE_OPTIONS=--no-experimental-webstorage`，`node node_modules/vitest/vitest.mjs run --maxWorkers=2 --minWorkers=1` 退出 0，59 项通过。Node 权限模式下执行 `node node_modules/vue-tsc/bin/vue-tsc.js -b` 和 `node node_modules/vite/bin/vite.js build` 退出 0，构建存在大分块提示。 |
| 心电后端 | 心电云端平台下设置 PYTHONTZPATH 指向 hl-env 的 tzdata/zoneinfo 后，`python -B -m unittest discover -s tests -v` 退出 0，299 项中 291 通过、8 项可选研究依赖跳过。初跑发现个人版部署清单漏模块，已补入 public_ecg 和 insights 并复测独立解包。 |
| 心电前端 | 心电云端平台下 `node --test --test-isolation=none "tests/*.test.cjs"` 退出 0，193 项通过。含安卓返回的页面分层测试。 |
| Android | `python -B 心电云端平台/android/build.py --linked --companion --sdk <本机SDK> --jdk <本机JDK> --build-root <临时目录>/public-android --signing-dir <原联测签名目录>` 退出 0，1.1.2（6）v2/v3 签名与对齐通过。原生 LinkClientTest companion 通过回环 TLS 测试，含一次性登录、防重放与工作台退出后会话失效。 |
| 一体版解包 | `node work/confirmedQA.cjs` 使用临时账号与独立运行时，验证注册、模拟绑定、授权、快捷登录、首页添加和编辑计划、日记保存自动打卡、375px 社区与百科、发起测量、13.1 秒提前结束、解读、返回心伴、撤销后 401。 |
| 公开回放 | `node work/publicQA.cjs`、`node work/publicAccountQA.cjs` 退出 0，验证只读报告、片段标注裁剪、登录及离线历史隔离。脚本与生成物仅本机保留。 |

模型接口只使用测试替身，未配置密钥或连接外部模型。新增阅读卡引用公开来源，仍需人工核阅。真机系统返回手势与进程回收、实物采集、异机 Windows 和正式部署尚未验证。

最终便携包在隔离环境执行 `runtime/python.exe -B -X utf8 showcase/showcase.py --verify`，初次退出 1（折叠授权面板后看不到账号），在标题显示账号后复跑退出 0。双窗口账号一致，11 条模拟记录，实采计数为 0。`python -B -m pytest -q tests/test_local_login.py tests/test_course_catalog.py --tb=short` 最终复测退出 0，2 项通过。验收后将 `work/integrated-final` 移至 `dist/心电健康助手-一体版`。

## 2026-12-21 工作台单次登录

- 首次回归在心电云端平台目录执行 `python -B -m unittest discover -s tests -p test_heartlife_bridge.py` 与 `node --test --test-isolation=none tests/web_state.test.cjs` 均退出 1。复现登录请求 422 和账号入口未接入。两个本机入口统一使用一次性票据，未授权时仅打开本人档案，不代替独立账号授予日记或测量权限。相同 Python 命令复测退出 0（16 项），`node --test --test-isolation=none "tests/*.test.cjs"` 退出 0（194 项）。
- 心伴 backend 使用 hl-env 执行 `python -B -m pytest -q --tb=short` 退出 0（130 项）。frontend 的 `node node_modules/vue-tsc/bin/vue-tsc.js -b` 和 `node node_modules/vite/bin/vite.js build` 均退出 0。Vitest 首跑受 localhost 解析限制，恢复本机解析后 4 项因 Node 的 localStorage 不可用失败。设置 NODE_OPTIONS=--no-experimental-webstorage 后 `node node_modules/vitest/vitest.mjs run` 退出 0（59 项）。
- 沿用上一节联测构建命令，临时构建目录 entry-android，APK 1.1.3（7）退出 0，签名、对齐、资源检查通过。安装真机未验证。便携包使用原一体版已校验运行时替换更新的服务、前端、说明与演示脚本，检查打包内容和 SHA256。
- 隔离运行时测试初次因目录和 Edge 权限失败。使用项目内独立 LOCALAPPDATA 及仅本机通信的 Edge，`runtime/python.exe -B -X utf8 showcase/showcase.py --verify` 退出 0，同一工作台账号、11 条模拟、0 条实采。开发机 `node work/entryQA.cjs` 首轮在打卡请求未完成时读到 0，改为等待请求成功后复跑退出 0。验证两个入口、首次无授权进入、授权后测量与报告、日记及计划、撤销后重新进入、退出与换号隔离。联测脚本与数据不入库。

## 2026-12-21 一体版交付回归 · 1.1.4（8）

按原改造清单复查，使用隔离目录、临时账号和回环监听。APK 页面通过配对消息通道连接 Windows 运行时。实际安装、实体返回手势、系统回收进程、外网部署和实物采集仍未验证，未配置或调用外部模型。

| 范围 | 命令与结果 |
| --- | --- |
| 返回及设备信息 | 旧包实测心伴确认框未消费返回、波形设备名为 undefined。心电云端平台执行 `node --test --test-isolation=none tests/linked_back.test.cjs tests/web_state.test.cjs` 退出 1，新增 2 项失败。修复后 `node --test --test-isolation=none "tests/*.test.cjs"` 退出 0，196 项通过。另修正等待连接时固定显示的 3 分钟时长。 |
| 摘要定位 | 旧页面返回时只显示首屏；改用返回记录 ID 匹配当前账号摘要。浏览器原生 :target 未能稳定匹配异步插入项。frontend 下 `node node_modules/vitest/vitest.mjs run tests/ecg-integration.spec.ts -t "marks only"` 退出 1，改用 Vue 显式标记当前记录后，设置 NODE_OPTIONS=--no-experimental-webstorage，执行 `node node_modules/vitest/vitest.mjs run` 退出 0，60 项通过，含同一天多条记录的定位。vue-tsc -b 和 vite build 均退出 0。 |
| 后端 | 心电云端平台设置 PYTHONTZPATH 指向 hl-env 的 tzdata/zoneinfo，`python -B -m unittest discover -s tests -v` 退出 0，300 项中 292 通过、8 项研究依赖跳过。含 AI 参数白名单、质量门槛及异常降级的替身测试。心伴 backend 用 hl-env 运行 `python -B -m pytest -q --tb=short` 退出 0，130 项通过。 |
| 登录与记录归属 | `node work/audit-legacy.cjs` 首次退出 1，回收站实际协议返回 409；按接口核对后复跑退出 0。独立账号隔离、授权前后身份、撤销快捷登录、只读权限、10 条模拟记录认领、拒绝跨账号读取、解读授权、回收站中拒绝访问和恢复通过。 |
| APK 与 Java | 沿用上一节构建参数，临时目录 audit-android，联测包构建退出 0，apksigner verify --verbose --print-certs 核对 v2/v3 及与原版相同的签名证书。javac 编译 LinkClient 与 LinkClientTest，`java -cp <临时目录> com.xiongbot.ecgrecords.LinkClientTest companion` 通过本机 TLS 及独立会话回归，退出 0，含 login_only 不授予心电读取权、票据一次性和工作台退出。 |
| 公开心电和排练 | `node work/audit-public.cjs` 退出 0，AFDB 提前结束、NSRDB 与 SVDB 各 300 秒，检查原库标注及无个人记录写入。最终独立包 `runtime/python.exe -B -X utf8 showcase/showcase.py --verify` 退出 0，11 条模拟、实采 0 条，干扰任务持续 30.1 秒，周报 18/21 次打卡和活动 225 分钟。 |
| 手机页面 | `node work/audit-phone.cjs` 用解包 APK 的静态资源、模拟 WebMessagePort 和真实本机配对服务。初次断言误从设备概览查任务及匹配到隐藏桌面导航，改为比对电脑实际轮询任务 ID 并限定可见入口，复跑退出 0。375px 下测试首页、计划创建暂停启用、关联、平直干扰、两端同任务、提前结束、解读、返回并高亮当前记录、日记保存回看、模拟不计入周报及实采计划、弹窗优先返回、帖子及文章。 |
| 百科复核 | 检查截图发现阅读卡摘要重复和未经核实的权威性描述。`node node_modules/vitest/vitest.mjs run tests/ui04-knowledge-report.spec.ts` 退出 1，2 项失败。修复列表、正文及朗读后，前端全量 60 项退出 0。重建前端和两端安装包，`node work/audit-reading.cjs` 退出 0，复核新 APK 单次登录、时长选项、科普正文及资料来源。 |

全量结果为 678 通过、8 跳过。临时联测脚本、截图及账号目录只保留在开发机。交付目录与范围见[版本与交付状态](../../docs/版本与交付状态.md)。

## 2026-12-22 · #101 单页面导航、移动布局与旧授权切换

工作台统一显示心电、日记、计划、发现和个人菜单。当前账号直接读取心电历史。跨档案的周报授权仅在本人核对权限并确认后切换。以下验证使用临时账号，未操作联测用户的真实档案。

| 范围与工作目录 | 执行记录 |
| --- | --- |
| 授权回归 · 心电云端平台 | `python -B -m unittest discover -s tests -p test_heartlife_bridge.py -k replacement` 退出 1，收到 422，预期为授权冲突 409。补充原关联校验与显式切换后退出 0。`python -B -X utf8 -m unittest discover -s tests -v -p test_heartlife_bridge.py` 退出 0，17 项通过。 |
| 前端 · heartlife/frontend | `node node_modules/vitest/vitest.mjs run tests/unified.spec.ts` 退出 1，缺少统一导航模块。实现消息校验、路由和返回处理后，设置 `NODE_OPTIONS=--no-experimental-webstorage`，运行 `node node_modules/vitest/vitest.mjs run` 退出 0，61 项通过。`node node_modules/vue-tsc/bin/vue-tsc.js -b` 和 `node node_modules/vite/bin/vite.js build` 均退出 0。构建仍有大文件分块警告。 |
| 后端 · heartlife/backend | `../../work/hl-env/Scripts/python.exe -B -X utf8 -m pytest -q --tb=short` 退出 0，132 项通过，覆盖原授权匹配与不匹配。 |
| 平台 · 心电云端平台 | `python -B -X utf8 -m unittest discover -s tests -v` 初次退出 1，云端包遗漏统一导航静态资源。补齐后使用本地 tzdata 设置 PYTHONTZPATH，复跑退出 0，293 项通过、8 项可选研究依赖跳过。`node --test --test-isolation=none "tests/*.test.cjs"` 初次退出 1，修正页面模拟对象和旧跳转断言后退出 0，196 项通过。 |
| 手机与电脑 · 仓库根目录 | `node work/one-compact.cjs` 退出 0，375 × 667 下验证抽屉、计划、同一测量任务、提前结束、报告与日记往返、周报排除模拟记录及切换账号。`node work/one-legacy.cjs` 首次退出 1，旧映射导致工作台登录返回 409。限制旧映射的处理对象及确认条件后退出 0。最终复测两份日志均到达 DONE，确认旧授权失效、当前日记保留且可撤销新授权。 |
| 联测与交付 · 仓库根目录 | `work/suite115/runtime/python.exe -B -X utf8 work/one-tls.py <JDK的java.exe> work/one-java` 退出 0，覆盖 Java 配对、会话与退出。`python -B -X utf8 -m unittest discover -s tools -p test_showcase_package.py` 退出 0，2 项通过。 |
| 便携版 | `runtime/python.exe -B -X utf8 showcase/showcase.py --verify` 首次退出 1，自动恢复会话期间头像尚未就绪。调整初始化时序后退出 0。12 月 22 日双窗口复跑退出 0，11 条模拟心电、0 条实采、9 天日记，验证周报、日记、社区、百科和报告。最终交付目录运行 `runtime/python.exe -B -X utf8 -m course --check` 退出 0。Windows 压缩包、APK 和使用说明的 SHA-256 全部匹配。APK 签名证书与 1.1.4 一致。 |

四套主测试共 682 项通过、8 项跳过，另有 2 项展示打包测试通过。联测范围为本机浏览器、Java 客户端和模拟信号。新版尚未在安卓实体手机安装，未验证硬件采集或部署线上服务。交付路径见[版本与交付状态](../../docs/版本与交付状态.md)。

## 2026-12-22 · #101 手机单机、公开回放与小屏复查

手机单机复用日记、计划、周报、波形绘制、百科和课程算法。手机独立档案加密保存在本机，电脑联测仍由工作台验证本人授权。以下用户操作均使用临时测试账号。

| 范围 | 命令与结果 |
| --- | --- |
| 公开数据 · 心电云端平台 | `python -B -X utf8 -m unittest discover -s tests -p test_public_ecg.py -k expanded` 退出 1，原目录只有 3 段。补充带固定校验值的 NSRDB 和 SVDB 各 5 段，按库名保留来源链接。`python -B -X utf8 -m unittest discover -s tests -p test_public_ecg.py -v` 退出 0，7 项通过。实际读取 13 段，每段验证 1、3、5 分钟报告。 |
| 手机适配 · 仓库根目录 | `node --test 心电云端平台/tests/phone.test.cjs` 首次退出 1，缺少手机模块。补实现后修复空存储和接口路径截取。新增接口用例首次失败，最终退出 0，5 项通过。检查密码错误、档案隔离、存储失败、按观测时刻截断、日记与打卡、周报空值、GET 只重试一次及写入不重试。 |
| 平台回归 · 心电云端平台 | `python -B -X utf8 -m unittest discover -s tests -v` 退出 0，302 项中 294 通过、8 项可选研究依赖跳过。`node --test --test-isolation=none "tests/*.test.cjs"` 退出 0，201 项通过。 |
| 生活模块 · heartlife/backend | 联测发现普通账号的挑战列表为空。`../../work/hl-env/Scripts/python.exe -B -X utf8 -m pytest -q tests/test_course_catalog.py --tb=short` 退出 1。复用课堂挑战初始化逻辑，已有百科库补齐缺失活动。全量 `../../work/hl-env/Scripts/python.exe -B -X utf8 -m pytest -q --tb=short` 退出 0，132 项通过，有一条测试依赖弃用提醒。 |
| 生活模块 · heartlife/frontend | 设置 `NODE_OPTIONS=--no-experimental-webstorage`。`node node_modules/vue-tsc/bin/vue-tsc.js -b`、`node node_modules/vite/bin/vite.js build`、`node node_modules/vitest/vitest.mjs run` 均退出 0，61 项通过。构建有分块大小提示，部分对话框测试提示缺少描述。 |
| 构建与原生连接 | 在心电云端平台用课程环境执行 `python -B -X utf8 -m course.package_windows ../work/suite116b --heartlife-env ../work/hl-env --public-ecg` 和 `python -B -X utf8 android/build.py --linked --companion --phone --sdk D:/workspace/bme-android-sdk --jdk <JDK> --signing-dir <原联测签名目录> --build-root <临时目录>`，均退出 0。联测 1.1.6（10）与 1.1.5 证书一致。重新编译 Java 测试，仓库根目录 `work/suite116b/runtime/python.exe -B -X utf8 work/one-tls.py <java.exe> work/116-java` 退出 0，验证配对、独立会话、单次登录票据和注销。 |
| APK 单机 · 仓库根目录 | `node work/116-phone.cjs` 首次退出 1，日记载入时本机请求路径多出斜杠，修正后退出 0。设置 PACK=1 后 `node work/116b-phone.cjs`、`node work/116b-timing.cjs` 均退出 0。用最终 APK 资源、隔离浏览器验证提前结束、整分钟计时、3 和 5 分钟加速时钟自动结束、报告、日记、计划、周报、公开回放、回收站、锁定及重新解锁。检查 320、360、375、390、430 像素宽度。 |
| 联测 · 仓库根目录 | `node work/116b-compact.cjs`、`node work/116b-legacy.cjs` 退出 0。使用 APK 静态资源、模拟消息端口和实际便携版回环服务，375 × 625 可用视口检查设备、趋势、设置、筛选、回收站、日记、计划、社区、挑战、百科、同任务波形、提前结束、报告、个人资料和周报。设置与筛选操作在首屏可达。原有 10 条记录在切换前可见，确认后旧档案失去权限，当前档案保留测量权和日记，撤销与账号隔离通过。 |
| 双窗口与交付 · 仓库根目录 | `python -B -X utf8 -m unittest discover -s tools -p test_showcase_package.py` 退出 0，2 项通过。使用 `tools/showcase/package_showcase.py` 加入排练资源后，执行 `work/health116b-run/runtime/python.exe -B -X utf8 work/health116b-run/showcase/showcase.py --verify` 退出 0，11 条模拟、0 条实采、9 天日记，社区、百科、报告和周报可用。`python -B -X utf8 work/116-deliver.py` 初次导入路径冲突、随后误报依赖库中的私钥头常量，修正导入与匹配后退出 0，核对压缩包、签名 APK 资源、13 段公开信号、2 种模拟信号和 135 篇阅读材料。 |

四套主测试合计 688 项通过、8 项跳过，另有 2 项打包工具测试通过。联测临时脚本及账号仅留开发机。未修改实际个人授权，未实连外部 AI、部署公网或接入真实硬件。安卓实体手机安装、系统返回与网络切换留到最后验收。

最终目录 `dist/心电健康助手-1.1.6/` 内 Windows 压缩包、APK、使用说明三项 SHA-256 复核一致。解压目录运行 `runtime/python.exe -B -X utf8 -m course --check` 退出 0。旧交付移至 `dist/历史版本/`，保留回退能力。

## 2026-12-22 · #101 · 本机统一档案与课堂资料 1.1.7（11）

| 阶段与位置 | 实际命令、退出码及覆盖 |
| --- | --- |
| 本机档案 · 根目录 | `python -B -X utf8 -m unittest discover -s tools -p test_merge_course_profile.py` 首次退出 1，缺少维护模块。实现后及整理导入后均退出 0，2 项通过。核对旧会话、计划与打卡关系、重复执行、冲突拒绝和快照。单人本机停服后运行 `python -B -X utf8 tools/merge_course_profile.py` 预览、追加 `--rehearse` 演练及经本人要求追加 `--apply <预览摘要>` 执行，退出 0。完成后复查已统一，完整性及外键检查通过。快照仅留在本人用户目录。 |
| 本人周报 · 心电云端平台 | `python -B -X utf8 -m unittest discover -s tests -p test_heartlife_bridge.py -k personal_week` 首次退出 1，路由返回 404。新增限本机登录账号读取的接口。`python -B -X utf8 -m unittest discover -s tests -p test_heartlife_bridge.py -v` 退出 0，18 项通过，覆盖本机开关、身份隔离、周一及有效时区。 |
| 平台回归 · 心电云端平台 | 扩充片段前 `python -B -X utf8 -m unittest discover -s tests -v` 退出 0，303 项中 295 通过、8 项可选依赖跳过。扩充后 `node --test --test-isolation=none "tests/*.test.cjs"` 退出 0，201 项通过。 |
| 公开心电 · 心电云端平台 | `python -B -X utf8 -m unittest discover -s tests -p test_public_ecg.py -k expanded` 退出 1，原目录 13 条。增加 MITDB、EDB、LTDB 的 11 段，按原始第一通道和零点处理。`python -B -X utf8 -m unittest discover -s tests -p test_public_ecg.py -v` 退出 0，8 项通过，24 段均实际计算 1、3、5 分钟报告。公开回放禁止归档。 |
| 科普和讨论 · heartlife/backend | `../../work/hl-env/Scripts/python.exe -B -X utf8 -m pytest -q tests/test_course_catalog.py --tb=short` 首次退出 1，只有 135 篇。增加四组阅读卡与问答后退出 0，补充从 15 组升级并重复加载的校验后仍退出 0。全量 `../../work/hl-env/Scripts/python.exe -B -X utf8 -m pytest -q --tb=short` 退出 0，132 项通过，有测试依赖弃用提示。根目录 `work/hl-env/Scripts/python.exe -B -X utf8 work/117-seed.py` 初次受沙箱文件访问限制退出 1，获准读取后内存演练、备份后加 `--apply` 均退出 0。171 篇、114 组虚拟讨论、3 项挑战，私人数据计数未变。 |
| 前端 · heartlife/frontend | 设置 `NODE_OPTIONS=--no-experimental-webstorage`，`node node_modules/vue-tsc/bin/vue-tsc.js -b`、`node node_modules/vite/bin/vite.js build`、`node node_modules/vitest/vitest.mjs run` 均退出 0，61 项通过。保留分块体积及对话框描述提醒。 |
| 构建 · 心电云端平台 | `python -B -X utf8 -m course.package_windows ../work/suite117 --heartlife-env ../work/hl-env --public-ecg`、`python -B -X utf8 android/build.py --linked --companion --phone --sdk D:/workspace/bme-android-sdk --jdk <JDK> --signing-dir <原联测签名目录> --build-root <临时目录>` 退出 0。用 `apksigner verify --verbose --print-certs` 对比 1.1.6 及本版 APK，退出 0，证书一致，v2 和 v3 通过。 |
| 本机集成 · 根目录 | `python -B -X utf8 -m unittest discover -s tools -p test_showcase_package.py` 退出 0，2 项通过。`python -B -X utf8 tools/showcase/package_showcase.py work/suite117.zip work/health117.zip <node.exe> <许可证> <playwright-core>`、解压后 `work/health117-run/runtime/python.exe -B -X utf8 work/health117-run/showcase/showcase.py --verify` 均退出 0。双窗口、报告、日记、社区、百科、周报通过，11 条模拟心电、0 条实采。 |
| Java 和小屏 · 根目录 | javac 编译 LinkClient、LinkClientTest 后 `work/suite117/runtime/python.exe -B -X utf8 work/one-tls.py <java.exe> work/117-java` 退出 0，覆盖登录票据、未绑定直接查看本人周报、登出失效。设置 PACK=1，以解出的 APK 资源执行 `node work/117-compact.cjs` 和 `node work/117-phone.cjs` 均退出 0。375 × 625 检查侧滑、计划、日记、同一任务、结束、报告、账户切换、私人周报、单机百科检索和 e0103 的 V4 来源。新账号日记无记录返回 404 符合预期。 |
| 交付 · 根目录 | `python -B -X utf8 work/117-deliver.py` 退出 0，核对压缩包内容、公开片段哈希、APK 的 26 组信号数据与 171 篇文章、跨端静态资源和私有文件排查。修正使用说明中的“波形回放”入口并重新核对三个 SHA-256。正式目录 `runtime/python.exe -B -X utf8 -m course --check` 退出 0。 |

临时验证脚本与运行数据放在忽略目录。以上均为本机软件测试，未在实体手机安装，未接入真实硬件或部署线上服务。

## 2026-12-22 · #101 · 扫码联测、原页面恢复与历次改造文档 1.1.8（12）

| 阶段与位置 | 实际命令与结果 |
| --- | --- |
| 配对状态 · 心电云端平台 | `python -B -X utf8 -m unittest discover -s tests -p test_course_link.py -v` 首次退出 1，缺少状态与扫码指引。加入受本机限制的状态接口后退出 0，4 项通过。验证无效配对不更新状态，手机不能获取配对页或状态，30 秒后切换空闲。 |
| Android 通信 · 仓库根目录 | `javac -encoding UTF-8 -d work/118-java 心电云端平台/android/src/com/xiongbot/ecgrecords/LinkClient.java 心电云端平台/android/tests/LinkClientTest.java` 首次退出 1，缺少 probe。实现后编译退出 0，`work/suite117/runtime/python.exe -B -X utf8 work/one-tls.py <java.exe> work/118-java` 退出 0，正确凭据返回 200，错误凭据返回 403，验证登录和退出隔离。 |
| 相机解码 · 安卓模块 | 添加 PairQrTest 后 javac 首次因缺少 PairQr.java 退出 1。实现后在心电云端平台执行 `python -B -X utf8 android/tests/verify_pair_qr.py <JDK目录>` 退出 0，使用桌面实际生成的 SVG 模块矩阵，旋转后解码成功。单独编译 Activity 时 PowerShell 拆分 JVM 语言参数导致退出 2，加引号后退出 0。Java 8 目标和兼容相机 API 有弃用提醒。 |
| 回归 · 心电云端平台 | `python -B -X utf8 -m unittest discover -s tests -p test_auth.py -v`、同命令指定 `test_platform_studio.py` 各退出 0，8 项和 10 项通过。`node --test --test-isolation=none "tests/*.test.cjs"` 退出 0，201 项通过。 |
| 构建与验签 | 心电云端平台运行 `python -B -X utf8 -m course.package_windows ../work/suite118 --heartlife-env ../work/hl-env --public-ecg` 和 `python -B -X utf8 android/build.py --linked --companion --phone --sdk D:/workspace/bme-android-sdk --jdk <JDK> --signing-dir <原联测签名目录> --build-root <临时目录>` 退出 0。`apksigner verify --verbose --print-certs` 退出 0，v2、v3 通过，签名与 1.1.7 相同。 |
| 打包联测 · 根目录 | 按上一版的打包命令使用 suite118 和 health118，退出 0。`work/health118-run/runtime/python.exe -B -X utf8 work/health118-run/showcase/showcase.py --verify` 退出 0，双窗口回归通过。设置 PACK=1，`node work/118-compact.cjs`、`node work/118-phone.cjs` 各退出 0，涵盖配对码收起与显示、模拟请求失败后恢复未保存的日记输入、两端保存结果、测量、报告、周报、切换账号及手机独立使用。 |
| 交付与文档 | `python -B -X utf8 work/118-deliver.py` 及最终目录 `runtime/python.exe -B -X utf8 -m course --check` 均退出 0。核对 APK、ZIP 和说明的哈希、公开片段、资源、ZXing 许可与私有文件排查。`python -B -X utf8 tools/sync_docs.py --write` 更新一份离线说明。运行 `python -B -X utf8 tools/check_docs.py`、`python -B -X utf8 tools/sync_docs.py --check` 及 `python -B -X utf8 -m unittest discover -s tools -p 'test_*.py' -v` 退出 0，工具测试 37 项通过，1 项因系统不允许创建符号链接跳过。 |

本轮仅验证本地软件和回环联测。实体手机的安装、相机对焦、授权弹窗、切换 Wi-Fi、系统回收进程及硬件采集尚未验收。打包和浏览器临时验证脚本保留在忽略目录，源码验证入口见安卓说明。

## 2026-12-22 · 1.1.9 解读配置与手机导航

| 范围 | 验证记录 |
|---|---|
| Red → Green · 心电云端平台 | `python -B -X utf8 -m unittest discover -s tests -p test_coaching.py -v` 新增测试后退出 1，缺少预设与设置模块。实现后退出 0，3 项通过。验证逐次确认、参数范围、模拟限制、异常响应、超时、Windows 加密与损坏回退。 |
| 回归 | 同命令指定 `test_auth.py`、`test_platform_studio.py` 各退出 0，8 项、11 项通过，包含撤回访问、回收站、同意字段及配置变更。心电云端平台执行 `node --test --test-isolation=none "tests/*.test.cjs"` 退出 0，201 项通过。根目录 `work/suite119/runtime/python.exe -B -X utf8 work/one-tls.py <java> work/119-java` 退出 0。 |
| 打包 | 上一版 Windows 与 Android 构建命令将 118 改为 119，各退出 0。APK v2、v3 验签与 1.1.8 签名比对通过。根目录 `python -B -X utf8 work/119-deliver.py` 和成品目录 `runtime/python.exe -B -X utf8 -m course --check` 各退出 0。补充外层启动说明后重新计算及验证 SHA256。旧版归档因后台占用中断，恢复至原目录后核对三个校验值和 5956 个 ZIP 条目一致。 |
| PASS · 软件联测 | `work/health119-run/runtime/python.exe -B -X utf8 work/health119-run/showcase/showcase.py --verify` 退出 0。PACK=1 时 `node work/119-phone.cjs`、`node work/119-compact.cjs` 退出 0。以打包页面和回环服务验证单机操作、断线保留输入、日记、周报、任务同步、手机返回及账号隔离。模拟提供方验证取消零请求、确认一次请求。 |
| 本机配置 | 用户在本机完成固定模拟参数的 DeepSeek 实连测试并反馈成功。便携包 `runtime/python.exe -B -X utf8 -m course.ai_setup --status` 退出 0，已配置。合成数据预览确认可加载，未提交个人测量。 |
| 工具 | 根目录 `python -B -X utf8 -m unittest discover -s tools -p 'test_*.py' -v` 退出 0，37 项通过，1 项因符号链接权限跳过。 |

本轮未在实体手机或模拟器安装 1.1.9，浏览器使用 APK 解出的页面资源。未验证真实硬件，不作临床评价。

## 2026-12-22 · 安卓联测与 1.1.10 小屏体验

| 范围 | 验证记录 |
|---|---|
| 1.1.9 实测 | 使用成品 Python 启动 `work/emu119-pc.py`，仅绑定本机回环。Android 15、API 35、720 × 1520、320 dpi，独立测试实例。首次扫码因虚拟相机画面裁切退出 1，调整输入画面后 `python -B -X utf8 work/emu119-scan.py` 退出 0，证书和地址一致。 |
| 模拟器与 DeepSeek | `python -B -X utf8 work/emu119-flow.py`、`emu119-ai.py` 退出 0。电脑发起 60 秒合成测量，手机提前结束，实录 23.6 秒，有效 21.6 秒。先取消后确认，仅一次真实请求，五项汇总值为模拟、23.6、21.6、92、74。提供方返回 review，手机显示本地限定的波形复核建议。未发送实采数据。 |
| 账号与连接 | 同命令执行 `emu119-network.py`、`emu119-extras.py`、`emu119-reverse.py`，各退出 0。断网、自动恢复、手动重连和退到后台后活动输入仍为 37，保存后周报显示 37 分钟。计划打卡、社区、百科、挑战通过。手机发起并提前结束第二次模拟，共 16.8 秒。更换工作台服务并复用同一端口后显示需重新配对，`emu120-manual.py` 退出 0。单机脚本首次界面读取超时退出 1，唤醒测试实例再执行 `emu120-single.py` 退出 0，系统返回保护、单机报告、公开回放与逐搏分类通过。 |
| Red → Green | 心电云端平台执行 `node --test --test-isolation=none "tests/*.test.cjs"`，空列表用错绑定提示退出 1，更改后退出 0。另增同一断线重复提示测试，`node --test --test-name-pattern='paired connection failures' tests/web_state.test.cjs` 显示失败，修正后全量 JS 退出 0，203 项通过。执行 `python -B -X utf8 -m unittest discover -s tests -p test_coaching.py -v`，解读重复心率时退出 1，更改后退出 0，3 项通过。 |
| 后端及工具 | 上述 Python 命令分别指定 test_auth.py、test_platform_studio.py、test_account_lifecycle.py，退出 0，各通过 8、11、4 项，包含多次登录、旧令牌和测量重启恢复。根目录 `python -B -X utf8 -m unittest discover -s tools -p 'test_*.py' -v` 退出 0，37 项通过，1 项因符号链接权限跳过。 |
| 1.1.10 模拟器回归 | Windows 及 Android 使用 1.1.9 台账的构建命令，工作目录后缀 121，分别退出 0。使用 `python -B -X utf8 work/emu121-task.py` 覆盖安装（14），扫码登录，`emu121-flow.py` 两端测量 19.3 秒，有效 17.3 秒，电脑重复登录后手机仍保留独立会话。执行 `emu121-reconnect.py` 和 `emu121-single.py`，断网只显示一处说明，联网后记录恢复，单机报告及公开回放可用，均退出 0。 |
| 帮助页与最终构建 | 界面巡检发现帮助内容与账号模式不符。执行 `node --test --test-name-pattern='local help' tests/web_state.test.cjs` 首次退出 1，修改后全量 JS 退出 0（204 项）。最终构建只更新两个帮助页资源。运行 `work/122-rebuild.py windows` 对照原包仅 index.html 与 experience.js 内容变化。安卓运行同脚本 android 参数，复用已核验同版 APK 的单机数据，由原 build.py 构建签名。两者退出 0。复现可直接使用常规完整构建。 |
| PASS · 成品 | 运行 `python -B -X utf8 work/122-deliver.py`、`apksigner verify --verbose --print-certs`、成品 `runtime/python.exe -B -X utf8 -m course --check` 退出 0。核对 APK 与 1.1.9 同一签名，v2/v3 通过，检查 24 段公开记录、两种模拟片段、171 篇阅读内容、私有文件及交付校验值。最终 APK SHA256 为 `69ad4be38b225c1c11b548c8e87e1f1f617206d5e2f90438bbeda87b05d29966`。 |
| PASS · 页面与联测 | `node work/121-phone.cjs` 退出 0。联测脚本首次两轮因匹配到隐藏标题和按钮名称不符退出 1，限定抽屉内按钮后 `node work/121-compact.cjs`、最终 `node work/122-compact.cjs`（PACK=1）退出 0，记录 30 个联测及电脑界面状态。AI 使用模拟响应验证取消与确认。执行 `work/health122-run/runtime/python.exe -B -X utf8 work/health122-run/showcase/showcase.py --verify` 退出 0。执行 `python -B -X utf8 work/emu122-task.py` 与 `emu122-flow.py`，最终 APK 覆盖安装后扫码、登录、联测帮助与返回均退出 0。 |

实连 DeepSeek 使用修订前的 1.1.9 完成，1.1.10 保留相同的请求与行动白名单，只调整展示。临时联测脚本与截图保存在忽略的 work 目录。测试范围为课堂个人版与模拟器，未逐项验证公网管理后台、所有屏幕与无障碍设置、实体手机或硬件采集。

## 2026-12-22 · Windows 1.1.11 健康建议与 Android 1.1.10 联测

| 范围 | 验证记录 |
|---|---|
| Red → Green | 心电云端平台执行 `python -B -X utf8 -m unittest discover -s tests -p test_coaching.py -v`，首次退出 1（5 项中 4 项失败），完成后退出 0（5 项通过）。覆盖五项参数、模拟标注、过期确认、数据不足、错误结构、危险内容、超时和加密配置。 |
| PASS · 回归 | 同一命令分别指定 `test_auth.py` 和 `test_platform_studio.py`，退出 0（8 + 11 项）。`node --test --test-isolation=none "tests/*.test.cjs"` 退出 0（204 项）。 |
| PASS · 实连 | 获得单次授权后运行 `work/123-one.py`，退出 0。临时库新建模拟测量，通过保存报告与确认接口调用一次 DeepSeek，参数为模拟、60 秒、有效 58 秒、97%、75 次/分，返回固定作息和记录心慌时间与活动的建议。未发送用户实采、日记、账号或原始波形。后续校验仅回放这两句文本。 |
| PASS · 打包与页面 | `python -B -X utf8 work/123-build.py` 退出 0。核验旧包 SHA256，更新 insights.py、报告模板和汇报指南，复用 1.1.10 运行环境。执行 `node work/123-compact.cjs`（PACK=1）和 `work/health123-run/runtime/python.exe -B -X utf8 work/health123-run/showcase/showcase.py --verify` 均退出 0。使用 APK 静态资源、浏览器模拟手机桥接与回环服务检查 30 个画面，覆盖取消和确认、建议分行、测量同步、断线恢复与账号隔离。双窗口使用模拟心电 11 条，实采 0 条。 |
| PASS · 成品 | `python -B -X utf8 work/123-deliver.py` 与交付目录内 `runtime/python.exe -B -X utf8 -m course --check` 退出 0。核对归档、源码、24 条公开心电、2 条模拟片段、171 篇阅读内容，检查个人数据库、凭据文件和私钥标记，复核 SHA256SUMS。Windows ZIP SHA256 为 `197666265cbf01458fbf98402e3c2b700a3327ae3be944785b74a29b711fff79`，APK 与 1.1.10 逐字节一致。 |

用户反馈 1.1.10 真机联测已完成连接、波形、报告、AI、日记、计划、周报、断线与后台恢复、公开回放、专业分析、社区、百科和挑战。跳过回收站。1.1.11 尚未真机复测。临时脚本和截图位于本地忽略的 work 目录，重复实连需重新确认。

## 2026-12-22 · 初筛意见与 AI 确认范围 1.1.12（15）

| 范围 | 命令及结果 |
|---|---|
| Red → Green | 心电云端平台执行 `python -B -X utf8 -m unittest discover -s tests -p test_coaching.py`，首次有效红测退出 1（2 失败、1 错误），最终加 -v 退出 0（6 项）。`node --test tests/screening.test.cjs tests/phone.test.cjs` 首次有效红测退出 1（4 项未通过），实现后全量测试剩 1 项，简化证据不足时的文案后 `node --test --test-isolation=none "tests/*.test.cjs"` 退出 0（207 项）。覆盖分段、心率边界、无分类与无标记、数据不足、逐项确认、旧版拒绝和异常回退。 |
| PASS · 回归 | 同一 Python 命令分别指定 test_course.py、test_platform_studio.py、test_android_package.py、test_personal_cloud.py、test_auth.py，依次通过 8、11、6、3、8 项，均退出 0。在线路径只用模拟响应，无付费调用，未向服务商传送测试数据或个人记录。 |
| PASS · 便携包与 APK | `python -B -X utf8 work/124-build.py` 以已验 SHA256 的 1.1.11 为底包，更新课程模块、模板资源和使用文档，校验未变文件 CRC。Android 构建首次受限中止，重试因相对签名路径失败，明确绝对目录后 `python -B -X utf8 work/124-apk.py android --sdk <SDK> --jdk <JDK> --build-root <英文临时目录> --signing-dir <原签名绝对目录> --linked --companion --phone` 退出 0，复用原 APK 已校验的离线 JSON，重新编译签名。完整构建入口见 android/README.md。 |
| PASS · 页面 | PACK=1 执行 `node work/124-phone.cjs` 和 `node work/124-compact.cjs`，以及成品环境 `runtime/python.exe -B -X utf8 showcase/showcase.py --verify` 均退出 0。复核 APK 单机页面、模拟手机桥接与回环服务、双窗口、断线保留输入、确认取消、切换账号，模拟测量 11 条、实采 0 条。 |
| PASS · Android 15 | 原测试实例被占用，C 盘临时空间不足，改在 D 盘独立临时模拟器 ECG_124 验证。`python -B -X utf8 work/124-device.py install` 退出 0，同签名从 1.1.10 覆盖升级到 1.1.12，新建单机档案并查看 16265 报告。case 初次匹配选项失败，改用 Android 暴露的控件标签，重跑退出 0。105 号 5 分钟共分类 401 搏，V 14、S 2，相邻间隔 411 对，38 对相差超过 50 毫秒。已关闭并清理新建模拟器。 |
| PASS · 交叉检查 | 成品 Python 执行 `work/124-cross.py` 退出 0。对 MIT-BIH 100、105 及模拟、平直信号分别检查 3.2、60、180、300 秒，APK 离线数据与 Windows 复算的分类、间隔和相邻变化计数一致。公开回放无外发入口。 |
| PASS · 交付 | `python -B -X utf8 work/124-deliver.py`、交付目录 `runtime/python.exe -B -X utf8 -m course --check` 退出 0。归档完整性、私有文件与密钥标记扫描、24 条公开记录、2 条模拟记录、171 篇文章和 SHA256SUMS 通过。Windows ZIP SHA256 为 `ffa8f266efc26a05fee5a155f6e92cd76a3fa8803213b6f94ccfa3e0e4834206`，APK 为 `3dcdd76da7a69938414354259092805689e037ccde6231da676774aefe40e8a3`。 |

本机 work 中的临时脚本和截图未入库。尚未进行 1.1.12 实体手机、硬件、临床有效性验证或新增字段的在线实连。

### 1.1.12 追加验证 · DeepSeek 七项模拟参数

经单次授权，使用 1.1.12 交付目录中的服务代码与临时测试库，执行 work/125-check.py dry 和 once 均退出 0。模拟记录 60 秒，有效 58 秒，质量 97%，平均心率 74.8 次/分，相邻间隔 70 对，其中差值超过 50 毫秒的有 0 对。仅一次 HTTPS 请求，deepseek-flash 两句建议均通过本地校验，返回 AI 辅助解读。实采 10 项未实连。无个人记录、日记或波形外发。此脚本仅用于这一次验证。

## 2026-12-22 · 1.1.13（16）公开回放与四段式报告

| 范围 | 验证记录 |
|---|---|
| Red → Green | 心电云端平台执行 `python -B -X utf8 -m unittest discover -s tests -p test_coaching.py`，首次退出 1（2 失败、1 错误），修订后 7 项通过。`node --test tests/screening.test.cjs tests/phone.test.cjs` 从退出 1（2 失败）到退出 0（9 项）。旧用途、额外参数、错误来源、片段长度变更及不合规解读不能绕过授权或内容检查。 |
| PASS · 回归 | 上述 Python 命令依次指定 test_coaching.py、test_course.py、test_platform_studio.py、test_android_package.py、test_personal_cloud.py、test_auth.py，加 -v 均退出 0（7、8、12、6、3、8 项）。`node --test --test-isolation=none "tests/*.test.cjs"` 退出 0（208 项）。 |
| PASS · DeepSeek | 使用单独临时账号及数据库运行 work/126-check.py dry 和 once，均退出 0。针对 MIT-BIH 105 前 300 秒重新计算汇总，先确认截短不附整段标注、跨时长授权无效，随后获得授权的单次调用仅发送公开回放 12 项汇总，无账号、日记、设备标识或波形。deepseek-flash 返回初筛解读、可能相关因素、日常建议、进一步检查。结果通过四字段内容校验。真实调用仅一次，后续界面全部使用此次响应回放。实采和模拟新版提示未实连。 |
| PASS · 交叉核对 | 原库前五分钟 417 搏中室性早搏 12 搏。课程模型完成 401 搏分类，V 类 14 搏、S 类 2 搏。模型提示需逐搏对照，数量差不能换算为误判数。实连后应用补充了模型已分类数与原库总数的区别。原库来源与解读局限见[心伴一体版](../../docs/心伴一体版.md#兼容的-ai-接口)。 |
| PASS · 成品 | 运行 work/126-build.py 与 work/126-apk.py android，参数同 1.1.12，使用原签名和已校验的 1.1.12 资源，退出 0。PACK=1 运行 `node work/126-phone.cjs`、`node work/126-case.cjs` 退出 0。验证单机回放、浏览器模拟联测和电脑端的 105 号报告、确认取消、四段原文与页面宽度。work/126-deliver.py、成品 `runtime/python.exe -B -X utf8 -m course --check`、SHA256SUMS 复核通过。Windows ZIP SHA256 为 `e6074d81ca2703ab01da3cbff12a2c88cc44d19a83d84358859451a86ad63382`，APK 为 `be6c6f6fe5a867dd772af1a114a5e87086dc1b47d07f9bd54ddcb8a650db3c6d`。 |

脚本和回放响应仅在本地忽略的 work 目录，不重复调用在线接口。1.1.13 未重新安装到模拟器或实体手机，未作硬件、临床或公网验证。

## 2026-12-22 · 1.1.14（17）面向使用者的心电解读

| 范围 | 验证记录 |
|---|---|
| Red → Green | 心电云端平台执行 `python -B -X utf8 -m unittest discover -s tests -p test_coaching.py`，初次退出 1（5 失败）。修改后有 2 项因“也就是”被错误拦截，调整后退出 0（8 项）。`node --test tests/screening.test.cjs` 从退出 1（4 失败）到退出 0（4 项）。覆盖不发送参考标注、过滤算法比较、禁止无依据的早搏和个人确诊、保留行动建议及就医条件。 |
| PASS · 回归 | 工作台首次回归因就医提醒标题变化退出 1，恢复标题后再次执行上述 Python 命令加 -v 分别指定 test_coaching.py、test_platform_studio.py、test_course.py、test_android_package.py、test_personal_cloud.py、test_auth.py，均退出 0（8、12、8、6、3、8 项）。`node --test --test-isolation=none "tests/*.test.cjs"` 退出 0（208 项）。 |
| PASS · 单次实连 | 获得本轮单次授权后，工作台临时库执行 work/127-check.py dry 和 once，均退出 0。仅向 DeepSeek 官方服务发送一次公开 105 号前五分钟 10 项心电汇总，未发送原库标注、记录编号、波形、个人资料或日记。deepseek-flash 说明可能的早搏及感受、诱因、如何记录及何时带记录看医生。应用校验通过。后续仅回放已返回文本，未再次请求。 |
| PASS · 成品 | 运行 work/127-build.py 与 work/127-apk.py android（构建参数同 1.1.12，复用已核验的 1.1.13 运行环境和单机 JSON）均退出 0。PACK=1 下运行 `node work/127-phone.cjs`、`node work/127-case.cjs` 验证单机、浏览器模拟联测与电脑端，检查原库对照仅在本地专业分析、取消不发请求、确认显示四段解读与独立就医提醒。work/127-deliver.py 检查归档完整、源码与资源一致性以及私有文件标记。交付目录核对 SHA256SUMS，运行 `runtime/python.exe -B -X utf8 -m course --check`。 |

临时脚本和响应只在本机 work 目录。未在新版本实连模拟或实采数据，未覆盖安装至实体手机或系统模拟器。未验证临床有效性或公网部署。

## 2026-12-22 · 1.1.15（18）日常使用与手机返回

| 范围 | 验证记录 |
|---|---|
| Red → Green | 心电云端平台运行 `node --test tests/health.test.cjs`，初次退出 1（原默认 180 秒）。心伴前端运行 `node node_modules/vitest/vitest.mjs run --maxWorkers=2 --minWorkers=1 tests/quick-plan.spec.ts`，初次退出 1（未实现 dailyChoices）。修改后完整套件均通过。保留用户已有时长，模拟快捷入口核对唯一、已绑定且就绪的设备。 |
| PASS · 心伴 | 在 heartlife/frontend 执行 `node node_modules/vue-tsc/bin/vue-tsc.js -b` 与 `node node_modules/vite/bin/vite.js build` 均退出 0。Node 26 首次完整 Vitest 运行因测试环境缺少 localStorage 退出 1，设置 `NODE_OPTIONS=--no-experimental-webstorage` 后执行上述 Vitest 命令去掉文件名，退出 0（最终 63 项）。追加日记测试覆盖恢复草稿、另一端修改后的选择和新会话隔离，`vue-tsc -b --noEmit` 退出 0。 |
| PASS · 平台 | 在心电云端平台运行 `node --test --test-isolation=none "tests/*.test.cjs"`，首次因旧时长假设、返回测试桩和空列表文案退出 1，修正后退出 0（210 项）。Python 3.12 运行 `python -B -X utf8 -m unittest discover -s tests -p test_coaching.py -v`，分别指定 coaching、platform_studio、course、android_package、personal_cloud、auth 套件，退出 0（共 45 项）。 |
| PASS · 成品 | 本机 work 目录使用 129-build.py 校验并复用 1.1.14 的 Windows 运行环境，替换变更的应用文件、全部心伴构建资源与说明。129-apk.py 复用已校验的单机 JSON。首次使用 Python 3.9 构建失败，切换 3.12。发现一份临时 APK 使用了公网签名，改用联测签名重建后确认和 1.1.14 证书一致。129-deliver.py 检查归档及包内隐私标记，`runtime/python.exe -B -X utf8 -m course --check` 退出 0。 |
| PASS · 交互 | 使用成品资源、临时档案及回环服务，设 PACK=1、NODE_PATH 指向心伴前端 node_modules，执行 `node work/129-phone.cjs`、`node work/129-flow.cjs`、`node work/129-case.cjs` 各退出 0。覆盖单机时长与提前结束、日记、打卡、周报、恢复记录、320 像素小屏、双端同步、断线输入保留、跨端草稿冲突、报告直达和专业分析返回。多个测试服务、模拟器和打包并行时，公开 105 回放有一次 JSON 编码内存不足，关闭额外测试进程后单独重跑通过。模型回复沿用上版 105 已获授权的文本，未再次调用外部 API。 |
| PASS · Android 15 | 只读测试 AVD ECG_API35，ADB 覆盖安装 1.1.14 → 1.1.15（18）。本机 emu129single.py 验证单机创建、测量、返回保护与保存。更新最终 APK 后用 emu129pc.py 和 emu129link.py 验证手动配对及登录。首次在采到信号前立即结束，显示“已取消，尚未采集”，没有报告。emu129retry.py 等待有效采样后提前结束，报告和返回通过。emu129recover.py 验证飞行模式恢复与列表入口，退出 0。 |
| 未验证 | 本版未在实体手机上安装，未测试实体相机、真实硬件采集、临床有效性和公网部署。日记草稿只在当前登录的内存中暂存。 |

## 2026-12-22 · 1.1.16（19）电脑和手机日常操作

| 阶段 | 执行与结果 |
|---|---|
| Red → Green | 心伴前端运行 `node node_modules/vitest/vitest.mjs run --maxWorkers=1 --minWorkers=1 tests/quick-plan.spec.ts`，初测缺少 sleepParts，退出 1。平台在 test_platform_studio.py 新增 test_compact_replay_defers_intermediate_filters、test_journal_draft_is_private_by_account_and_channel，首次两项失败（完整滤波数据未按需加载、草稿接口 404）。分别见本地 work/130-earlyvue.txt 和 work/130-early.txt。补全实现后相关套件通过。 |
| PASS · 跨端日记 | 本机 work/130-flow.cjs 检出手机保存 35 分钟后电脑从心电返回同一路由仍保留旧值，刷新时误入冲突选择。返回日记时先暂存当前输入，再重读同日数据。增加 ui03-home-journal-plans.spec.ts 覆盖同一路由重新进入，复测电脑读取 35、改为 42、加密暂存、刷新后恢复 42 通过。反向冲突仍须明确选择。 |
| PASS · 心伴 | 在 heartlife/frontend 设置 `NODE_OPTIONS=--no-experimental-webstorage --max-old-space-size=1024`，执行上面的 Vitest 命令去掉文件名，10 个文件、64 项通过，退出 0。一次并行复测遇到内存不足，另一轮 PowerShell 异常，最终串行重跑见 work/130-vuefinal.txt。运行 `node node_modules/vue-tsc/bin/vue-tsc.js -b` 和 `node node_modules/vite/bin/vite.js build` 均退出 0。Vite 有大文件提示。 |
| PASS · 平台 | 在心电云端平台执行 `node --test --test-isolation=none "tests/*.test.cjs"`，211 项通过。Python 3.12 执行 `python -B -X utf8 -m unittest discover -s tests -p test_coaching.py -v`，按同一方式运行 platform_studio、course、android_package、personal_cloud、auth，共 48 项通过。覆盖账号与草稿通道隔离、解读设置的验证失败保留和清除、回放与权限。 |
| PASS · 页面 | 版本升级前在临时回环服务和无头 Edge 中串行运行 work/130-flow.cjs、130-phone.cjs、130-case.cjs，均退出 0。验证 320 至 375 像素手机页面、电脑联测、提前结束与专业视图、计划打卡、单机离线恢复、回收站、公开样本 105 的建议交互。AI 使用之前获准的回复在本机回放，未发起新请求。 |
| PASS · 交付 | 核对 Windows 启动器文件版本、ZIP 和 APK 目录与内容、24 条公开数据、26 条手机片段及 171 篇文章。归档扫描首次在与模拟器并行时内存不足，改为分块校验后通过。APK 原签名一致。启动器在独立临时 LOCALAPPDATA 运行 `心电健康助手.exe --check`，验证窗体初始化、本地设置状态查询、两个服务启动和停止，退出 0。 |
| PASS · Android 15 | ECG_API35 只读模拟器先后执行 adb install -r 覆盖 1.1.15 → 1.1.16（19）。在 work/ 下运行 emu130single.py 验证单机测量和返回保护，emu130pc.py 使用解压后的运行环境和临时档案。首次流程中断，恢复临时服务后 emu130link.py 和 emu130recover.py 验证手动配对、证书确认、登录、测量、报告、返回、飞行模式重连和列表入口，退出 0。临时服务与模拟器已关闭。 |
| PASS · 成品回归 | WIN_DIR 指向解压后的应用文件，PACK=1，手机资源从最终 APK 提取。按顺序重跑 flow、phone、case 均退出 0，见 work/130-out-*.txt。移动到 1.1.16 交付目录后，重验三项 SHA-256、运行包内 `runtime/python.exe -B -X utf8 -m course --check` 和启动器 `--check` 均通过。文档及仓库检查通过，工具测试 37 项通过，1 项创建符号链接受限跳过。 |
| 未验证 | 实体手机覆盖安装、相机扫码和局域网联测留到最后。未做实际硬件采集、临床有效性验证、DeepSeek 新密钥实连或公网部署。 |

## 2026-12-22 · 1.1.17 补传中断恢复专项（隔离分支）

- 在 `heartlife/backend` 运行 `python -B -m pytest -q`，退出 0，134 项通过。增加日记与计划的只读核对测试，分别验证不存在、完全相同和内容不同三种情况。接口沿用原有版本比较逻辑。
- 在隔离目录用临时心伴数据库和无头浏览器 IndexedDB 模拟日记及打卡写入后丢失回执，重载并解锁后恢复。第二个会话核对睡眠 410 分钟、计划 1 项、打卡 1 次，另一账号为空。未操作生产服务或实体设备。

## 2026-12-22 · 云端与离线一体版 1.1.17（20）

| 结果 | 范围 |
| --- | --- |
| PASS · 后端 | 134 项通过。验证电脑导出仅含本人日记、计划与打卡，排除演示内容。 |
| PASS · 前端 | 65 项通过，类型检查与根路径和子路径构建通过。 |
| PASS · 隔离 HTTPS | 双窗口确认导入模拟测量、日记和计划。手机视口验证加密草稿刷新、保存、打卡和工作台周报。并发修改返回 409，保留两端内容并显示冲突。 |
| PASS · 安卓资源 | 原有加密档案迁移及重载、资料导出取消与失败、24 条公开报告、提前结束和趋势通过。 |
| 待验 | 真机覆盖安装、跨网络联测、实物采集。 |
| PASS · 1.1.17 成品 | 双窗口补传和跨账号隔离复测通过。联测页面断网草稿、另一端保存后的冲突恢复通过。Android 15 模拟器覆盖升级、单机报告与云端登录注册入口通过。 |
| PASS · 正式云端 | 已核对双库完整性、外键和原有数据。普通账号从工作台进入生活档案、计划及私人周报成功。仅验证在线 AI 授权预览。 |

### 1.1.17 追加验收

2026-12-22，在本机现有开发目录中运行以下验收。临时脚本、数据库、凭据和生成包不纳入仓库。命令仅标识本次执行，涉及公网写入或付费调用的命令不可作为自动回归任务。详见[版本与交付状态](../../docs/版本与交付状态.md#1117-全流程复测)。

| 环境与命令 | 退出码及证据 |
| --- | --- |
| 交付包与本机联测，`node work/132-pair.cjs` | 0。临时账号验证配对、实时测量、草稿冲突、重连、日记保存和电脑端重新加载。 |
| 回环 HTTPS，`python work/132-rehearse.py`、`node work/132-ux.cjs` | 均为 0。电脑与云端分别确认后导入 3 项，第二会话可见。并发日记写入得到预期的 409，保留两端内容。临时服务已停止，双库已清理。 |
| 隔离双账号，`python work/132-isolation.py SESSION` | 首次 1，新建库的默认共享设备触发注册保护。仅在临时库配置与正式环境一致的逐账号授权后为 0。验证鉴权、换号、撤销、重复补传、定时测量、设备变更、归档及恢复。 |
| 手机视口，`node work/132-daily.cjs` | 首次 1，测试保留原有 10 分钟却期望整点。显式选择 7 小时 0 分钟后为 0。周报显示睡眠 420 分钟、活动 38 分钟、打卡 1/1。计划编辑、撤销、暂停、恢复和切换账号后隔离通过。 |
| 正式云端，`python work/qa132.py flow` 和 `python work/qa132.py readback` | 均为 0。安卓发起、电脑同步结束、重登复看、实采和模拟统计隔离通过。 |
| Android 15 模拟器，`python work/mobile132.py single enable offline`、`python work/132-logout.py exit` | 均为 0。通过系统返回键切回单机。离线待传、恢复自动上传、退出登录后拒绝继续上传通过。 |
| 公开回放，`python work/qa132.py ai` | 0。单次授权实测成功，未提交个人资料。 |
| 正式页面，`python work/qa132.py discovery` | 探测脚本退出 0，内容验收未通过。三个正式列表为空，课堂模式有卡片。云端个人菜单仍显示旧关联入口。 |

实体安卓设备、硬件及生产回退未测。
