# 心电云端与工作台

**1.1.25 报告**　[AI 辅助解读](../docs/心伴一体版.md#兼容的-ai-接口)支持公开回放和有效实采报告。模拟记录仅本地展示。 观察重点和就医提醒由工作台提供，在线回复区分日常调整和心慌时可记录的线索。

**1.1.20 双向同步** 电脑与手机单机可分别确认本人云端账号，双向同步已保存的模拟测量、日记、计划与打卡。后台需在手机档案中单独授权。见[使用说明](../docs/心伴一体版.md#1120-双向同步)。

[项目首页](../README.md) · [快速开始](docs/快速开始.md) · [故障排查](docs/故障排查.md) · [文档导航](docs/README.md) · [源码地图](../docs/仓库导览.md)

心电健康助手 1.1.25 在同一工作台提供测量、报告、日记、计划、发现和私人周报。没有采集设备时可选择模拟终端。接入树莓派后，云端还负责分块上传、记录归属、后台分析和复核。见[系统架构](../docs/系统架构.md)。

| 入口 | 操作 |
| --- | --- |
| [云端工作台](https://62.234.150.104/) | 用本人账号登录，首次使用可自行注册。安卓联测版选「云端工作台」，手机和电脑共用账号，无需扫码 |
| Windows 便携包 | 完整解压后运行「心电健康助手.exe」。只用电脑选「电脑使用」，与手机同网联测选「手机联测」，再用手机扫码连接 |
| 安卓单机 | 选「手机单机」，使用本机加密档案。联网后可以选择与本人云端账号[同步](../docs/手机端与安卓安装包.md#开启双向同步) |

工作台提供本地解读。在线健康建议由 `course/insights.py` 生成，`course/platform.py` 校验来源、账号和本次确认。电脑、手机联测及单机共用 `course/web/screening.js`。手机单机仅显示本地结果。修改字段时同步检查[接口约定](../docs/接口约定.md#一体版专用接口)和客户端确认框。

## 报告中的心搏片段对照

1.1.25 的电脑端和联测 APK 共用报告页面。打开「心电 → 更多 → 波形回放」，选择一段公开记录并查看全段报告。选择「心搏片段对照」里的任一波形，或点 解读下方的「回看」，即可查看同一时刻的原始信号、滤波信号与心搏定位。点「返回片段对照」回到摘要。

两张图各覆盖五秒，采用相同的时间和幅值刻度。橙线为中心 R 峰，蓝色虚线为相邻 R 峰。前后间隔来自同一连续段内的有效 RR。质量未通过或超出已录时长的样点留空。公开回放 105 可对照两类模型标记，16265 可看间隔差最大处和另一处。标记是本地模型输出，不能据此确诊。分类统计覆盖所有分类输出，只有能关联到检测峰且有前后间隔的心搏才适合在图中对照。

模拟记录和有效信息不足的报告不显示对照。生成对照图无需联网，查看片段不会触发 AI 调用。在线解读仍需逐次确认，新增的时间位置、间隔与波形留在本地。离线演示文件中的解读来自公开示例的历史实测，已标注来源。

界面设计参考 [Zio 报告中的代表性心电片段](https://www.irhythmtech.com/us/en/solutions-services/irhythm-service/reporting)、[PhysioNet LightWAVE 的时间与标注定位](https://physionet.org/static/lightwave/doc/about.html)和 [EDFbrowser 的标注跳转](https://www.teuniz.net/edfbrowser/EDFbrowser%20manual.html)。实现沿用项目本身的信号处理与筛查结果。

## 使用与开发入口

- [一体版操作](../docs/心伴一体版.md) · [云端工作台登录](../heartlife/docs/心电集成.md#云端工作台登录) · [测量、日记与周报](../docs/12月26日软件汇报.md#用心伴完成一次无硬件演示)
- [版本对照](../docs/版本与交付状态.md#版本对照) · [公开试用版 1.1.0 说明](../docs/心电健康助手.md) · [当前部署记录](../docs/统一部署.md#独立版本上线记录)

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
- [手机使用流程](docs/使用说明.md#手机使用流程) · [同网联测和断线恢复](../docs/12月26日软件汇报.md#中断和恢复)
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
| [android/](android/README.md) | Android 联测、手机单机、公开试用版及构建工具 |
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

使用配套的 [Windows 便携包与安卓联测包](../docs/心伴一体版.md) 时，手机与电脑使用相同的本机账号。测量按时结束或提前结束后，由电脑保存实际记录。两端均可复看报告。需要跨设备保存时，在电脑「我的 → 补传到云端」中核对来源和目标账号，由两个窗口分别确认。

从源码启动完整工作台，请先按[心伴和工作台构建说明](../heartlife/docs/心电集成.md#在已有依赖的-windows-环境构建)准备前端、独立 Python 环境和公开片段。在当前目录执行 `python -m course --heartlife`，手机联测另加 `--share`。可用 `--address` 指定本机私网 IPv4。默认仅供本机使用。

基础心电演示可运行 `python -m course` 或双击[启动课程汇报.cmd](启动课程汇报.cmd)。免登录备用回放为 `python -m course --offline`，使用单独的本机索引。另见[排练和数据来源](../docs/12月26日软件汇报.md)、[云端个人工作台扩展](deploy/README.md#云端个人工作台)。
