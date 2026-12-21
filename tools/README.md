# 仓库检查工具

[项目首页](../README.md) · [贡献指南](../CONTRIBUTING.md) · [CI 与发布约定](../docs/协作质量与发布.md)

| 文件 | 用途 |
| --- | --- |
| [双窗口独立打包](showcase/package_showcase.py) | 复用已校验的 Windows 心伴版，附加离线排练入口和运行依赖。参数见下文 |
| [一键展示](showcase/一键展示.cmd) | 配合 [Windows 心伴版](../docs/12月26日软件汇报.md#一键展示与样例数据) 启动双窗口，在独立目录生成模拟记录、日记与周报 |
| [run_checks.py](run_checks.py) | 分别启动终端 Python、云端 Python 和网页测试 |
| [check_repository.py](check_repository.py) | 检查已跟踪文件的常见私密/生成路径、私钥块及 Python 语法 |
| [check_docs.py](check_docs.py) | 离线检查已跟踪 Markdown 链接、章节锚点和四份终端/云端打包白名单 |
| [sync_docs.py](sync_docs.py) | 从 Markdown 生成两个离线 README，并从报告 JSON 生成结果摘要；`--check` 检查同步 |
| [test_documentation.py](test_documentation.py) | 文档检查器与生成同步的回归用例 |
| [test_repository_policy.py](test_repository_policy.py) | 仓库策略检查器的回归用例 |
| [prepare_cloud_release.py](prepare_cloud_release.py) | 仅供手动发布工作流核对所有者、准确 main 提交及质量检查后，复用云端白名单准备源码包与来源记录；不部署 |
| [test_cloud_release.py](test_cloud_release.py) | 发布权限、版本、检查结果和来源记录的边界验证 |
| [package_system_release.py](package_system_release.py) | 从干净提交打包心电云端、心伴后端与同 SHA 的生产前端；校验静态入口和整包清单 |
| [test_system_release.py](test_system_release.py) | 统一包的版本错配、缺失资源、链接、白名单、清单与兼容交付测试 |

按 [开发环境](../README.md#开发环境) 安装依赖后，从**仓库根目录**执行：

```powershell
.\.venv\Scripts\python.exe tools/check_repository.py
.\.venv\Scripts\python.exe -m unittest discover -s tools -p "test_*.py" -v
.\.venv\Scripts\python.exe tools/check_docs.py
.\.venv\Scripts\python.exe tools/sync_docs.py --check
.\.venv\Scripts\python.exe tools/run_checks.py --suite pi
.\.venv\Scripts\python.exe tools/run_checks.py --suite cloud
.\.venv\Scripts\python.exe tools/run_checks.py --suite web
```

省略 `--suite` 会依次执行三个套件。两个 Python 工程由独立进程和工作目录运行，避免同名模块相互影响；网页测试需要 Node.js，Tk 界面测试需要显示环境。

发布前的 Windows/Android 打包检查与完整 CI 覆盖范围见 [协作质量与发布](../docs/协作质量与发布.md)。本机软件检查不替代 STM32 编译或实物联调。

云端与心伴使用[统一部署](../docs/统一部署.md)流程：前端以 `VITE_BASE_PATH=/heartlife/`、`VITE_RELEASE_SHA=完整提交SHA` 构建，`package_system_release.py --check` 验证真实产物。所有者发布入口 `prepare_cloud_release.py --with-heartlife` 在原云端包之外生成统一包及独立来源记录；不加参数保留原单模块行为。

算法研究另有 `Algorithm evaluation tests`：安装云端 `requirements-research.txt` 后运行 `tests/*benchmark*.py`，检查同输入、匹配边界、分类分母、断流及报告一致性，不下载公开心电数据库。全量数据实验按[研究工具](../心电云端平台/research/README.md)独立执行，不在每次 CI 中重复长时评测。

每个模块有快速开始、使用说明、故障排查三份现行 Markdown。修改这些说明或公开报告 JSON 后，执行 `python tools/sync_docs.py --write`。生成后先将新增文档纳入 Git，再运行链接与同步检查。仅改文档时优先运行仓库工具、策略、链接及生成同步检查；仓库 PR 的完整 Quality gate 仍按 CI 配置执行。历史 `docs/archive/` 原文不参与生成。链接检查支持行内/引用链接、Markdown 标题和 HTML 锚点，忽略代码示例中的链接，不访问外网；文件名大小写按 Git 跟踪清单核对。生成文本中的在线链接用于精简离线包查阅，文档原文仍采用仓库相对链接。

### Windows 双窗口独立包

准备课堂版 Windows ZIP、Windows x64 的 Node.js 可执行文件及同版本 LICENSE、心伴前端锁文件所对应的 playwright-core 目录。在仓库根目录运行以下命令。打包器只读取本地文件，目标 ZIP 必须是新文件。

```powershell
python tools/showcase/package_showcase.py work/base.zip work/portable.zip C:\node\node.exe C:\node\LICENSE heartlife/frontend/node_modules/playwright-core
```

完整解压后运行根目录的 `一键展示.cmd --verify`。此入口用包内运行环境和系统 Edge 检查两个登录会话、日记与周报、模拟心电及实采隔离。运行时数据另存于当前用户目录。保留原有的单机、手机联测和离线备用入口，手机不能直接接入双窗口的隔离账号。
