# 部署与打包工具

[云端首页](../README.md) · [云端文档](../docs/README.md) · [版本与发布流程](../../docs/协作质量与发布.md)

当前服务器采用[统一部署](../../docs/统一部署.md)，同一提交交付心电云端、心伴后端及生产前端。再按[部署与升级](../docs/部署与升级.md)选择终端或客户端构建目标。当前功能和实际安装包分别核对[交付状态](../../docs/版本与交付状态.md)；本目录保留的旧安装流程有各自适用范围。

## 按目标查阅

| 目标 | 说明 | 主要文件 |
| --- | --- | --- |
| 当前统一服务器 | [统一部署](../../docs/统一部署.md) | [统一打包](../../tools/package_system_release.py) |
| 仅心电 Linux 服务 | [独立初装说明](linux/部署说明.txt) | [linux/](linux/)、[单模块源码打包](package_cloud.py) |
| 手机公网 HTTPS | [手机公网访问](linux/手机公网访问说明.txt) | [公开入口配置](prepare_public.py) |
| Windows 免安装客户端 | [使用与构建](desktop/README.md)、[用户说明](desktop/使用说明.txt) | [桌面打包](package_desktop.py)、[启动器](desktop/Launcher.cs) |
| Android 客户端 | [安卓工程说明](../android/README.md) | [android/](../android/) |

## 升级与维护脚本

| 文件 | 用途 |
| --- | --- |
| [create_bootstrap.py](create_bootstrap.py) | 引导安装包生成 |
| [create_app_update.py](create_app_update.py) | 应用更新包生成 |
| [create_model_update.py](create_model_update.py) | 模型更新包生成 |
| [linux/update_desktop.py](linux/update_desktop.py) | 服务器端桌面包更新 |
| [build_app_icons.py](build_app_icons.py) | 应用图标生成 |
| [prepare_historical_relay.py](prepare_historical_relay.py) | 历史中转流程准备 |

运行目录、参数与先决条件以对应说明和脚本为准；不要仅因文件位于此目录就从此目录启动。构建产物不提交 Git，下载包通过 Releases 分发。合并源码与实际部署分别记录，操作正式服务器或设备须在当前任务授权范围内。

## 云端个人工作台

从心电云端平台目录执行 `python deploy/package_cloud.py --personal`。输出为 `deploy/dist/personal/ecg-cloud-linux.zip`，清单包含网页、模拟终端、原有终端算法源码、模型权重与评测摘要。没有本机私有案例、账号、运行数据库或局域网配对组件。标准打包命令和统一部署流程默认不启用扩展。

在独立测试环境中先验证现有账号、设备和历史记录。使用当前服务的 Python 环境与持久化目录，安装 requirements.txt 和 requirements-model.txt。保持原 HTTPS 入口、账号认证、管理员、单进程和公网校验。显式设置 ECG_DEPLOYMENT=cloud、ECG_AUTH_REQUIRED=1、ECG_COOKIE_SECURE=1 和 ECG_PERSONAL_WORKSPACE=1。公网模式保留 ECG_PUBLIC_ACCESS=1。自主注册仍由原有 ECG_SELF_REGISTER 控制。启用扩展后，原账号就能使用模拟测量，原有实采记录与模拟数据分别统计。

验收时在手机和网页选择同一个服务。登录后确认原记录可读，在一端发起任务，另一端结束，核对记录编号、报告时间及设备归属。确认跨账号不可见。回退前等待所有任务完成，备份数据，关闭扩展开关并重启服务。既有平台仍能读取已保存的记录。服务切换不自动导入电脑账号或本地波形。

启用后可在“云端归档”生成连接码，由电脑工作台发起单向归档。保持 HTTPS 证书校验，不重定向两个 /api/studio-transfer/ 写入接口，不记录 X-ECG-Archive 请求头。云端以会话和专用授权限定接收账号，电脑只发送模拟测量的生成参数和标识。验收时还应检查撤销授权、重复提交和不同账号隔离。关闭扩展前请撤销测试授权。

该包用于独立验证，不会自动改动生产数据库或替代主分支的统一发布流程。
