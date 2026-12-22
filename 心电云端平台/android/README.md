# 心电健康助手 · 安卓安装包

**课堂联测 1.1.10（14）**　使用配套的 `ecg-linked.apk` 与 Windows 便携包。支持应用内扫码、手动配对及手机单机。联测时只显示原生连接状态与返回入口，手机单机保持离线。联测断线时看手机顶栏，短时断线可自动恢复，提示「需重新配对」时先保留未保存的输入，再从「连接管理」断开并扫描新码。电脑配置 DeepSeek 后，在合格的保存报告中逐次确认调用。见[构建联测包](#独立课堂联测包)和[现场联测](../../docs/12月26日软件汇报.md#手机和电脑联测)。以下公开版的权限和版本号仅适用于公网应用。

下载入口：[Android 1.1.0 公开试用版](https://github.com/XiongBoT/bme-ecg-system/releases/tag/android-v1.1.0-preview.1)。公开包 `ecg-records-1.1.0.apk` 为 171,470 字节，构建自 `87f23ba`；沿用原签名，APK v2/v3 签名、文件对齐、安装信息和资源清单已通过检查，公开下载摘要一致。尚未进行安卓手机实机安装验收。当前仓库公开，平台中的个人记录仍需登录本人账号访问。

应用使用已有项目账号，预设服务器 `https://62.234.150.104/`。界面资源随 APK 安装；账号、设备、心电记录和分析仍由现有服务器提供，需要联网。无需在手机填写服务器地址，也不包含任何预设账号密码。

支持 Android 8.0（API 26）及以上，需要保持 Android System WebView / Chrome 更新。应用不需要相机、定位、麦克风、通讯录或广泛存储权限。下载 CSV 时由系统文件选择器选择保存位置。

## 当前源码与公开下载

服务器已于 2026-11-27 统一部署 `6ac70ff3`；这不会替换 APK 内置页面，也不代表树莓派或实体手机已完成验收。新增心伴入口、导航和片段标注可先从[手机浏览器](https://62.234.150.104/)访问，心伴绑定步骤见[集成指南](../../heartlife/docs/心电集成.md)。

公开下载为上方 1.1.0（4）试用版，构建自 `87f23ba`，包含健康助手 #47、统一管理后台 #48、工作流 #46 和更新提醒 #53。随后合入的 #56 片段标注与自动备份未包含于该 APK；再次发布包含新资源的包时须提高版本编号。各端发布与部署以[统一状态页](../../docs/版本与交付状态.md)为准。

已记录的本地 1.0.2 包构建自 `8c25db0`，包含手机优化和此前账号管理，但早于数据库 PR #34。当前源码包含后续资源，需从选定提交重新构建才能纳入；APK 文件名和版本号不能代替源码提交记录。CI 使用临时签名验证构建，不能用于覆盖正式签名安装。

## 生成 APK

需要 Python 3.10+、JDK 17+ 和 Android SDK。先阅读并接受 [Google Android SDK 许可](https://developer.android.com/studio#command-tools)，再使用自动安装脚本；`-AcceptSdkLicense` 表示执行者已确认许可。其他电脑不会自动沿用本机路径或许可确认。

双击 `生成安卓安装包.cmd`，或在普通 PowerShell 执行：

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\setup-and-build.ps1" -AcceptSdkLicense -JdkPath "你的JDK目录"
```

脚本下载官方命令行工具并校验官方 SHA-256，安装 Android 35 与 Build Tools 35.0.0，然后编译、签名、验证 APK。SDK 默认放在 `D:\workspace\bme-android-sdk`；完整组件已安装时直接复用。通过独立的 Python 安装入口传递已批准的许可确认，并检查组件实际存在，避免 Windows PowerShell 管道编码造成误跳过。环境变量仅对该进程有效，不修改系统环境变量或系统执行策略。首次 SDK 下载需要能访问 `dl.google.com`。

Windows 构建中间文件放在 SDK 下的 `app-build` 英文目录，避免 aapt2 无法识别中文目录；可用 `build.py --build-root` 指定其他英文路径。源项目保留在原目录。执行日志位于 `work/setup-build.log` 和 `work/sdk-install.log`。

已有 SDK/JDK 时可直接编译，不联网下载依赖：

```powershell
python build.py --sdk "你的安卓SDK目录" --jdk "你的JDK目录"
```

当前源码准备输出 `dist/ecg-records-1.1.1.apk`，内部版本 1.1.1（5），包含新版导航和管理分区草稿保留；发布任务见 [#63](https://github.com/XiongBoT/bme-ecg-system/issues/63)。构建同时生成 SHA-256、签名验证记录和构建信息。只有脚本退出成功且该 APK 存在时，才表示安装包生成完成。1.1.1 尚待审核发布，公开下载仍以上方 Release 为准；1.0.2 仅有历史本地构建。后续构建须记录实际源码提交，不能沿用旧包摘要。界面变化与验证边界见 [当前手机交付与验收](../../docs/手机端与安卓安装包.md#当前验证与待验收)。

将 APK 传到安卓手机，点击文件并按系统提示允许该文件来源安装。完成后打开“心电健康助手”，用项目账号登录。服务器和设备上传链路需正常运行；应用不承担离线分析或树莓派采集程序的职责。

## 签名与后续更新

首次构建生成项目独立发布密钥，保存在 `work/signing/ecg-release.jks` 与 `work/signing/store-password.txt`。这两个文件必须私下备份，不能上传 GitHub、发给安装用户或放入 APK。后续覆盖安装必须继续使用同一签名密钥，并增加 manifest 的版本编号。现有密钥不完整时脚本会停止，不自动替换。

本包是项目直接分发的 APK，未上架应用商店。编译/签名成功不等同于手机实机验证。

在另一个工作树构建时，可在 `build.py` 命令后加入 `--signing-dir "原签名目录"`，直接读取原签名对，不复制到工作树。显式目录缺少任一文件时停止构建，不生成替代密钥。新克隆没有原私钥，只能生成自己的试验签名，不能覆盖安装项目正式签名版本。

<a id="更新提醒源码待发布"></a>

## 更新提醒（试用包已包含）

安装包含此功能的新 APK 后，启动或从后台返回时会自动检查公开版本信息，通常每 24 小时最多一次；检查失败也计入间隔，调整系统时间向过去时会重新建立间隔。可随时在顶部“说明 → 检查更新”主动检查。仅发布信息的 `version_code` 大于已安装版本时提示新版；选择“稍后”继续使用，选择“查看新版”才会在系统浏览器打开本仓库的 Android Release 页面，自行下载和覆盖安装。

自动检查失败时保持安静；手动检查区分“无法获取可用版本信息”和“暂未发现比当前版本更新的可用版本”。未发布、缺少 Android 版本信息或服务器尚未部署更新接口时，不能据此判断已是最新版。应用退到后台时不会弹出新提示，重新可见后再处理检查结果。

检查只访问固定 HTTPS `/api/updates`，不附带登录 Cookie、账号或心电数据，不使用 CSV 导出线程，不自动下载或安装，不新增权限。连接保持系统证书与主机名校验，禁止跳转；整次请求以 6 秒为截止时间，到时主动断开连接，迟到响应不作成功处理，响应最多 16 KiB。发布链接只接受 `github.com/XiongBoT/bme-ecg-system/releases/tag/android-v版本号`（可带 `-preview.N`），更新说明以有长度限制的普通文字显示。

**旧 1.0.0 试用 APK 没有此检查器。** 需先手动安装上方采用原签名的 1.1.0（4）试用包；刷新网页不能替换旧 APK 的内置界面或原生代码。新版已公开下载，但更新提醒还需服务部署 `/api/updates` 及最新版本清单。本次没有升级服务器或验证实机覆盖安装。

普通 JDK 可独立验证地址、版本、间隔、响应读取和前后台检查状态。在 `android/` 中运行（`javac` / `java` 需位于 PATH）：

```powershell
javac -encoding UTF-8 -d work/update-tests src/com/xiongbot/ecgrecords/WebPolicy.java src/com/xiongbot/ecgrecords/UpdatePolicy.java src/com/xiongbot/ecgrecords/UpdateClient.java src/com/xiongbot/ecgrecords/UpdateCheckState.java tests/UpdatePolicyTest.java tests/UpdateClientTest.java tests/UpdateCheckStateTest.java
java -cp work/update-tests com.xiongbot.ecgrecords.UpdatePolicyTest
java -cp work/update-tests com.xiongbot.ecgrecords.UpdateClientTest
java -cp work/update-tests com.xiongbot.ecgrecords.UpdateCheckStateTest
```

这些是软件回归检查；原生弹窗、后台恢复、系统浏览器跳转、断网提示及同签名覆盖安装仍需安卓设备验收。

## 心电健康助手 1.1.0

新增登录页账号申请（管理员审核）、记住账号／密码、日／月／年趋势、1／3／5 分钟远程采集、设置与管理员设备详情，操作及部署顺序见[使用说明](../../docs/心电健康助手.md)。保持原包名与原签名；原生保存使用 Android Keystore AES-GCM，仅在成功登录、核对服务器账号后加密持久化，不将密码写入网页存储或 URL。退出保留主动记住的资料，设置中可清除；实体手机上的加密保存与覆盖升级仍待验收。

## 实现与验证

- Java 原生容器 + 随包网页资源，保留统一前端代码，避免手机端与浏览器版独立维护两套业务逻辑。
- 本地资源映射到预设 HTTPS 站点的相同来源；`/api/` 请求沿用服务器 HTTPS、HttpOnly Cookie、账号隔离与 CSRF 校验。
- 不使用 JavaScript 原生对象桥，不接受任意服务器地址；拒绝非预设来源的导航及初始资源请求，不允许 HTTP 明文或忽略 TLS 错误。普通 API 的后续重定向由 WebView 网络实现处理，来源回调不等同于所有重定向链的检查。
- CSV 导出禁止重定向并核对服务端用户标识、当前登录和内容长度。先完整下载到私有临时文件，再写入用户选择的位置；失败尽力删除不完整目标，临时文件用后清理。服务器不提供长度时，能识别网络异常但不能据此证明记录行数完整。
- APK 隐藏 Windows 下载入口。管理后台、账号、设备和数据库页面在固定项目网址的系统浏览器打开，保留原有筛选条件与页内位置；需在浏览器独立登录，应用不传递登录凭据。新版入口须云端部署及重新构建 APK 后可用。
- 不自动缓存心电数据，不包含 SDK、样例记录、凭据或模型数据；仅明确列出的网页资源进入 APK。
- 手机交互、账号清空、日期校验、失败重试和导出分派通过 Node 回归测试；地址/路径策略通过 Java 独立测试。
- 当前 1.1.0 延续“记录、设备、我的”导航，结果从记录进入。“预览报告”只整理当前已读取的结果和波形片段，标明读取时间、范围与来源；不自动保存或分享。
- 用户在报告预览主动点击打印后，固定 `ecg-report://print` 入口核对来源与手势，读取有效快照，交由禁用脚本、文件访问和网络的独立 WebView 打印。取消或结束后清理该 WebView。浏览器版使用浏览器打印，系统是否提供 PDF 保存需在目标设备验收。
- CSV 完成保存后可主动选择“打开文件”，只向用户选择的文件查看应用授予该文件读取权限；没有查看应用时，已保存文件仍保留在所选位置。
- 需要实机确认：安装/启动、登录与退出、记录筛选与波形、后台再打开、断网重连、修改密码、CSV 保存、覆盖升级。云端尚未部署的接口功能仍取决于对应服务器版本。

官方依据：[WebViewClient](https://developer.android.com/reference/android/webkit/WebViewClient)、[HTML 打印](https://developer.android.com/training/printing/html-docs)、[AAPT2](https://developer.android.com/tools/aapt2)、[命令行构建与签名](https://developer.android.com/build/building-cmdline)。

## 独立课堂联测包

1.1.8 仅在联测包中声明可选相机。点「扫码连接电脑」时申请权限，后置相机只在扫码弹窗中工作。关闭弹窗或退到后台释放相机。拒绝权限可用「手动配对」。解析只接受 ECG1 文本，仍需核对地址与指纹。电脑响应后才打开工作台。回到前台或网络恢复时检查原连接，保留页面输入。

构建前将 [ZXing Core 3.5.3](https://repo.maven.apache.org/maven2/com/google/zxing/core/3.5.3/core-3.5.3.jar) 放到仓库根目录的 `work/core-3.5.3.jar`，不要提交 JAR。构建器校验 SHA-256 `8d8064c1636fdaef7189dd9055c7d59950a8940a12f2293956446ec3c109fd82`，离线编译并带入 [Apache 2.0 许可](ZXING-LICENSE.txt)。公开版构建无需此依赖。联测版完整构建使用 `--linked --companion --phone`，只传 `--linked` 不含生活页面与单机资源。


在原构建命令后追加 `--linked`。产物为 `dist/linked/ecg-linked.apk`，应用标识追加 .linked。同一应用内可选择云端工作台或电脑工作台。前者使用原有服务器登录与设备授权，后者使用电脑配对后的本机账号。请在两端选择同一服务。使用电脑工作台时，复制配对文本后可点“从剪贴板粘贴并核对”。只有点击时才读取剪贴板，仍需与电脑核对地址和指纹。云端归档码与手机配对文本用途不同。按[同网联测流程](../../docs/12月26日软件汇报.md)配对电脑。联测窗口使用随包页面和 WebMessagePort，HTTPS 请求由 LinkClient 发送，登录会话仅在当前连接中保留。关闭联测窗口后需重新连接。配对码和电脑账号不传给项目公网入口，导出请在电脑操作。

在心电云端平台目录用课程 Python 环境执行 `python -B -X utf8 android/tests/verify_pair_qr.py <JDK目录>`，可用电脑生成的临时二维码验证旋转画面的解码与空帧处理。测试不访问摄像头。

构建检查只验证 APK 文件。JVM 可运行 LinkClientTest，带参数时从标准输入接收测试进程的回环配对码。实际扫码、系统网络权限和设备 WebView 仍须真机验收。

## 手机单机与联测版 1.1.10（14）

手机单机的实时心率、报告和趋势均值显示一位小数，没有读数时显示“—”。从公开报告返回会恢复所选记录和计划时长，提前结束也保留原选择。启动页的左右留白与系统栏分开处理。

从仓库根目录执行 `node --test 心电云端平台/tests/phone.test.cjs`。要复测打包后的页面，使用已安装 HeartLife 前端开发依赖的环境，将联测 APK 解压到临时目录，执行 `node 心电云端平台/android/tests/replay.cjs "<解压目录>/assets"`。默认使用本机 Edge，可用环境变量 `BROWSER_CHANNEL` 选择已安装的浏览器通道。此测试检查 24 条公开记录、返回操作、提前结束、历史隔离和心率显示。安装、系统栏、相机和覆盖升级另在安卓上验证。

使用带课程算法依赖的 Python 环境，在心电云端平台目录运行 `python -m course.public_ecg` 准备 24 个已校验的公开片段。构建根路径的 HeartLife 前端。构建 APK 时追加 `--linked --companion --phone`，显式指定原联测签名目录。仅当已打包单机资源时才显示此入口。构建时预计算 360 Hz 滤波波形、质量帧、已确认心搏与分类时刻。禁止读取个人实采文件作为手机素材。

单机 WebView 使用独立的 phone.invalid 源，禁止外部页面和网络 API，无 Java 配对消息端口。名称选择加密档案，密码仅用于本机派生密钥。锁定后需重新解锁。手机模式与电脑模式不交换数据，卸载或遗忘密码无法恢复。电脑联测用「连接管理」主动重连或断开，重启服务仍需重新配对。

## 历史一体联测版 1.1.5（9）

联测 APK 使用 `--linked --companion`，配套相同构建的 Windows 便携包。左侧右滑或头像可打开个人菜单，底栏包括心电、日记、计划、发现和我的。本机登录后从本地资产加载生活视图，独立的生活会话仍由 LinkClient 按路径管理。顶部「连接管理」用于确认断开。

联测包签名和公网客户端签名可能不同。应先对照上次联测 APK 的签名证书摘要，明确指定对应的签名目录。不能仅凭同名密钥文件认定能覆盖安装。

## 历史联测版 1.1.4（8）

此编号仅用于 linked 包，保留原联测签名和包名。安装包不包含个人库和公开波形。配对后通过电脑工作台读取数据。顶部「返回」、硬件返回和 Android 13 及以上的系统返回回调按页面层级收起弹窗、报告或导航。根页面退后台，不主动断开。连接信息不持久化，重启服务或系统回收进程需重新配对。菜单「断开」保留二次确认。使用与联测边界见[一体版说明](../../docs/心伴一体版.md)。
