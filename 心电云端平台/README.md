# 心电云端与工作台

**1.1.20 独立候选版** 电脑与手机单机可分别确认本人云端账号，双向同步已保存的模拟测量、日记、计划与打卡。后台需在手机档案中单独授权。见[使用说明](../docs/心伴一体版.md#1120-联测候选版)。

**课堂一体版**　使用 [Windows 便携包与安卓联测包](../docs/心伴一体版.md) 可通过模拟终端完成测量、报告、日记、打卡和周报。电脑启动窗口点「手机联测」，手机扫码后登录同一工作台账号。见[同网排查](../docs/12月26日软件汇报.md#中断和恢复)。升级课堂版时请同步更新电脑端和联测 APK，使用 [1.1.19 报告解读流程](../docs/心伴一体版.md#兼容的-ai-接口)。

工作台在本地完成初筛和逐搏分类。在线健康建议由 `course/insights.py` 生成，`course/platform.py` 校验来源、可见范围和本次确认。电脑、手机联测及手机单机共用 `course/web/screening.js`。手机单机没有在线调用入口。修改服务端字段时同步检查[接口约定](../docs/接口约定.md)和客户端确认框。

以下介绍公网和硬件部署。

接收树莓派记录，按账号与设备管理数据，提供波形回看及后台分析。手机浏览器和电脑访问服务器网页；Android 使用随 APK 安装的页面，Windows 启动器在 `deploy/desktop/`。

[项目首页](../README.md) · [系统架构](../docs/系统架构.md) · [文档分类](docs/README.md) · [源码地图](../docs/仓库导览.md) · [算法入口](../docs/算法与评估.md)

[心电工作台](https://62.234.150.104/)已启用原项目账号的云端生活档案入口。[独立心伴](https://62.234.150.104/heartlife/)保留独立账号，可按[关联步骤](../heartlife/docs/心电集成.md#云端工作台登录)启用快捷登录。当前程序与安装包分别看[版本对照](../docs/版本与交付状态.md#版本对照)，服务器维护先看[独立版本上线记录](../docs/统一部署.md#独立版本上线记录)。

## 使用与开发入口

- [连接心伴](../heartlife/docs/心电集成.md) — 一次性绑定码、本人摘要、另行授权的固定时长测量及私密心电周报；新安装默认关闭，本次服务器已完成集成配置，实际账号流程待验收。
- [心电健康助手 1.1.0](../docs/心电健康助手.md) — 账号申请与审核、登录记忆、趋势、1／3／5 分钟测量、设置和设备详情；已合入主分支；公开下载、部署和实机验收分别见交付状态。

- [管理员指南](../docs/管理员指南.md) — 入口、申请审核、设备开通、账号操作与维护。
- [任务中心与人工复核](docs/使用说明.md#统一工作流程) — 本人上传/分析进度、默认关闭的自动分析及复核状态。
- [统一部署](../docs/统一部署.md) — 同一版本交付两个服务及心伴前端；[部署与升级](docs/部署与升级.md)说明终端及 APK 的更新顺序与恢复边界。
- [云端协作者上手](docs/云端协作者上手.md) — 腾讯云身份切换、项目实例、服务器日志检查及部署交接。
- [下载电脑端与打开网页](../README.md#应用下载)
- [快速开始](docs/快速开始.md)、[使用说明](docs/使用说明.md)、[故障排查](docs/故障排查.md)；[离线文本](README.txt) 自动生成，原文快照在历史目录。
- [统一管理后台](docs/使用说明.md#统一管理后台) — 运行总览、账号详情、设备查询及单账号授权，贯通记录与维护。
- [管理员账号管理](docs/使用说明.md#管理员账号管理) — 搜索、筛选、创建、重置密码、停用/恢复及撤销登录。
- [数据库管理](docs/使用说明.md#数据库管理) — 存储概况、记录整理、完整性检查与服务器本地备份。
- [片段标注](docs/使用说明.md#片段标注)与[每日备份](docs/使用说明.md#每日自动备份) — 已合入主分支，备份计划默认关闭；服务器与客户端交付另见下方状态页。
- [版本与交付状态](../docs/版本与交付状态.md) — 当前源码、下载、部署与待验收项；[阶段记录](docs/云端工作台迭代.md)保留历史设计和测试证据。
- [手机使用流程](docs/使用说明.md#手机使用流程) — 健康助手延续“记录、设备、我的”，包含报告预览与帮助；公开 APK 与源码版本分别登记。
- [Windows 客户端构建](deploy/desktop/README.md)、[Linux 部署](deploy/linux/部署说明.txt)、[手机 HTTPS 访问](deploy/linux/手机公网访问说明.txt)
- [Android 试用版下载与验收边界](../docs/手机端与安卓安装包.md)、[Android 工程与构建](android/README.md)
- 历史流程复现：[2026-10-29 笔记本中转](docs/自动连接说明.txt)、[2026-10-28 开发板演示](docs/开发板上传演示说明.txt)。新账号登录使用根 README 的 HTTPS 入口。

## 目录与职责

| 位置 | 职责 |
| --- | --- |
| [server.py](server.py)、[run_server.py](run_server.py) | 服务端与启动入口 |
| `*_store.py`、[device_routes.py](device_routes.py)、[analysis_tasks.py](analysis_tasks.py) | 账号、设备、记录与持久分析任务 |
| [database_management.py](database_management.py)、[database_backup.py](database_backup.py)、[maintenance_tasks.py](maintenance_tasks.py) | 管理元信息、服务器本地备份及独立维护任务 |
| [admin_console.py](admin_console.py) | 管理总览、账号与设备分页元信息及单项授权 |
| [account_applications.py](account_applications.py)、[health_routes.py](health_routes.py) | 账号申请、日/月/年趋势与远程固定时长测量 |
| [workflow_store.py](workflow_store.py)、[workflow_routes.py](workflow_routes.py) | 自动分析意图、任务中心、人工复核与运行总览 |
| [web/](web/) | 手机/电脑网页、PWA、波形与操作界面 |
| [android/](android/README.md) | Android 试用客户端、资源与构建工具 |
| [cloud_model/](cloud_model/README.md) | 云端模型适配器及固定版本依赖；[来源](cloud_model/SOURCE.json) |
| [physiology_analysis.py](physiology_analysis.py) | 独立 QRS/RR 后台分析、结果版本与输入门控 |
| [research/](research/README.md) | 离线评估；其中检测与统计两个纯函数模块供云端复用 |
| [deploy/](deploy/README.md) | 按目标查找云端、Windows 打包和升级工具 |
| [tests/](tests/) | Python、网页脚本与 Windows 启动器检查 |
| [docs/](docs/README.md) | 使用、部署进度与历史流程分类 |
| [docs/archive/](docs/archive/README.md) | 历史技术方案、阶段验证 |

根目录 `.cmd`、`.ps1`、连接及验证脚本按[辅助工具索引](tools/README.md)分类查阅，保留原运行路径。`requirements*.txt` 仍放在模块根目录。测试方式统一见 [贡献指南](../CONTRIBUTING.md#检查与实物联调)。

`work/`、`outputs/`、`deploy/dist/`、`.cloud_private/` 和采集数据属于本地运行内容，不加入 Git；下载包通过 Release 或正式网页分发。

## QRS/RR 分析

安装 `requirements-model.txt` 后即可运行 QRS/RR，不要求启用分类模型。记录上传完成后，在手机或电脑的“心搏与间期（QRS / RR）”面板点击分析；后台排队并保存结果，退出页面不影响已接受的任务。页面显示 R 峰数、平均 RR、换算心率、质量门控比例、有效时长/点数、排除原因及 RR 变异性。没有可靠正常窦性间期标记时，HRV 明确显示不可用。

单记录上限 100 万采样点（360 Hz 时约 46 分钟）；模拟、模式不明或质量不足的记录可能没有可用结果。原始记录和分类结果分别保留。接口及升级/回退边界见 [接口约定](../docs/接口约定.md#独立-qrsrr-分析)。服务与页面版本须配套，实际交付以[统一状态页](../docs/版本与交付状态.md)为准。

## 12 月 26 日课程工作台

使用配套安卓联测版时，安装 cryptography 和 reportlab 后运行 `python -m course --share`。可用 `--address` 指定本机的私网 IPv4。默认启动不开放局域网。两端共享同一任务和报告，计划时间到达或提前结束时由电脑自动保存。

云端也可从同一套代码构建[个人工作台扩展](deploy/README.md#云端个人工作台)。需要原有账号和服务器记录时，两端均选云端。演示时可让两端都连接电脑。需要另存模拟测量时，先在已启用扩展的云端工作台生成连接码，再在电脑工作台核对账号并授权。归档方式和服务中断处理见[软件联测说明](../docs/12月26日软件汇报.md)。

在当前目录运行 `python -m course` 或双击 [启动课程汇报.cmd](启动课程汇报.cmd)。进入原平台的本机实例，在登录页注册个人账号，从“我的记录”选择“案例回放”。回放可自动保存，并能从原记录列表打开测量详情，切换个人摘要与专业分析。可绑定模拟设备、认领合成历史、查看独立演示趋势和清理回收站中的本人演示记录。使用独立本机数据库和随机端口，正式账号和部署不变。免登录备用入口为 `python -m course --offline`。[演示流程、验收范围和数据说明](../docs/12月26日软件汇报.md)汇总了案例与操作。
