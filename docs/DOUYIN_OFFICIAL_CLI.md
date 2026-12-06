# 抖音官方 CLI（Windows Beta）

## 连接与授权

在运行 CLab 的电脑上，按抖音官方指南独立安装。Windows x64 已验证官方版本化 ZIP、SHA-256 清单和原生可执行文件。安装包附带官方 Skill；CLab 源码和安装包均不分发该工具及 Skill。CLab 是独立开源项目。

- 在「同步与设置 → 同步与进度」展开「抖音官方 CLI 连接检测」，检查版本和本机授权状态。
- 工作台查找 `CREATORLAB_DOUYIN_CLI` 指定的绝对路径，或 Windows 默认安装目录及 PATH。使用官方 ZIP 解压目录时，在启动工作台前设置该环境变量。命令行使用 `douyin-open-cli --version` 确认版本。
- 扫码前先阅读抖音 CLI 使用说明，并在手机上核对授权范围。用本机终端运行 `douyin-open-cli auth login`，按该命令提示确认。1.0.12 按文档申请该版本全部默认权限，未提供仅申请自有作品列表权限的 CLI 开关。
- 用 `douyin-open-cli auth status` 核对本机登录。官方 Skill 描述 Windows 默认使用注册表与 DPAPI，CLab 不接收或保存凭据。过期和续期以实时报错为准。需要退出时可执行官方 `auth logout` 清除当前本机登录态；该操作不会作为错误后的自动步骤。

[抖音开放平台公告](https://developer.open-douyin.com/forum/synthesize/post/6b11b48ad8bbe09fad62690b) · [官方安装指南](https://lf-aihub.douyinpic.com/obj/developer/douyin-open-cli/douyin-open-cli-installation-guide.md) · [官方 CLI 使用说明](https://lf3-cdn-tos.draftstatic.com/obj/ies-hotsoon-draft/microapp/86028a46-aa98-44d8-96eb-7b6add11cbe9.html)

## 将作品导入 CLab

1. 在「同步与设置」添加自己的抖音账号并选择「本次同步账号」。展开「抖音官方 CLI 导入作品」，点击「读取最新作品」。
2. 在「待核对的抖音采集」检查作品和目标账号，勾选归属并点击「确认归属并入库」。完成后到「作品库」查看。
3. 有更多页时，可用「读取更早一页」逐页读取。该入口每页请求官方上限 30 条，按实际返回条数显示。抖音过滤结果后，一页可能少于 30 条，此时仍可能有下一页。授权失效时按 CLI 提示重新登录。

待核对记录和作品留在本机库。可核对的互动字段为点赞、评论、收藏和分享，播放、完播等字段按真实可用情况保留空白。旧作品的原有字段仍按原观测时间使用。官方导入使用手动触发，定时更新仍由原浏览器采集入口处理。

缺播放、完播或图文阅读时，可点同页「用网页补采详细指标」。这会打开创作者中心采集窗口；出现登录或验证码时在窗口处理。报告和 CSV 可查看字段来源与时间。互动总数可能来自较新 CLI 观测，而比例仍使用与播放匹配的同源观测。

确认入库后，工作台缓存官方返回的原封面，同时保存与作品 ID 对应的链接、视频／图文类型和图文图片张数（以本次返回的图片清单为准）。先前导入的作品可重新读取并确认，工作台按作品 ID 更新原记录并补缺，保留已有本地封面。封面下载失败时，作品数据仍会入库。

## 1.0.12 命令与数据能力

2026-12-04 从官方版本接口查询到 1.0.12，使用官网 CDN 的 ZIP 和同版本清单核对哈希后在 Windows x64 启动。安装指南虽同时提供脚本，本次采用手工 ZIP 路径。未在官方公告、安装指南及发行包内确认对应的 GitHub 源码、包管理器包或独立更新日志。资料以实际帮助和发行包中的 Skill 为准。

| CLI 命令 | 输入与输出 | 当前证据 |
| --- | --- | --- |
| `--version`、`help` | 文本版本及分组／命令帮助 | 实际 Windows 启动通过 |
| `self update --check` | 查询版本更新；Windows 更新使用新发行包 | 帮助和 Skill 可查；版本直接通过官方接口核对 |
| `auth status` | 本机 JSON，含登录、凭据状态及权限元数据 | 空会话返回未登录 |
| `auth login` | `--begin` 或 `--no-wait` 获取二维码，`--complete` 查询同一请求；JSON | 发码及扫码完成实测成功；续期及失效回归待验 |
| `auth logout` | 清除本机授权和待确认流程；JSON | 帮助及文档确认；未清除系统现有凭据 |
| `video list` | 自有作品，`--count` 1–30，`--min-time` 和 `--max-time` 为毫秒；按 `Cursor` 更新 `--max-time`。JSON | 未登录返回 `AUTH_REQUIRED`；扫码后连续两页各 2 条，游标递减，两页作品 ID 无重复；历史覆盖和最终页待验 |
| `video text`、`video parse` | 同一文本接口，输入 `--video-id` 或 `--data` 的 `item_id`；文档列出 `high_quality_text` | 可访问的账号、作品和文本范围待验 |
| `user favorites` | 自己收藏的作品，初始查询 1–30 条，时间参数单位微秒。JSON | 未登录返回 `AUTH_REQUIRED`；非对标数据 |
| 账号资料、粉丝数、第三方账号清单、站内搜索、评论、平台写入 | 当前包无对应业务子命令 | 根级和分组帮助核对；不外推到其他官方接口或版本 |

真实响应的 `data.AwemeList[].ItemInfo` 中观察到基础资料、封面或图文列表及点赞、评论、收藏、分享计数。当前样本未确认播放、完播、阅读深度和受众等字段。应用和服务端限流、账号类型、多账号切换、缓存／导出／商业使用和再分发条件待确认。验证只记录字段结构与汇总结果。

Windows 上执行 `--version` 共 5 次，进程耗时中位数为 0.406 秒。该命令只测本机启动和输出，不含网络、授权或作品查询。

[官方版本接口](https://open.douyin.com/api/douyin/v1/cli/version/) · [能力注册表](../creatorlab/douyin_cli_capabilities.json)

## CLab 接口

`DouyinOfficialProvider.connection_status()` 提供 CLab 核对后的版本和本机状态。`list_own_works(count=…, cursor_ms=…, cancel=…)` 只调用自有作品列表。连接层检查版本、输出大小、超时和错误。导入解析确认官方登录账号与作品的作者标识相同，只暂存作品标识、必要字段及作者标识的摘要。核对归属后记录官方来源和真实指标观测。

[升级进度](upgrade-progress.md) · [当前发布检查](RELEASE_CHECKS.md)
