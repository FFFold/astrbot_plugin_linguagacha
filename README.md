# AstrBot 译图插件

在 AstrBot 中通过统一指令 `/译图` 调用已部署的 LinguaGacha-Service，完成聊天图片翻译。

仓库地址：<https://github.com/FFFold/astrbot_plugin_linguagacha>

## 当前状态

- 版本 `0.1.1`，适配 AstrBot 4.x（`>=4,<5`）。
- 已实现 `/译图` 提交翻译、自动推送单语译图、引用回执取单语/双语图、状态查询与取消任务。
- 已适配 LinguaGacha-Service `0.157.0`：上游 LinguaGacha CLI 更新未改变服务 `/v1` 接口契约，插件调用方式保持兼容。
- 端到端验证基于 LinguaGacha-Service `0.155.0`（`/v1` 接口契约与 `0.157.0` 相同），在本地 AstrBot 4.30.5 + WebChat 使用两页漫画完成：
  - 引用含图消息提交后约 2 分 50 秒完成翻译，自动推送 2 张单语译图；
  - 引用回执发送 `/译图 状态` 返回已完成、进度 100% 及单语/双语各 2 张；
  - 引用回执发送 `/译图 双语` 返回 2 张左右并排的双语对照图；
  - 显式任务 ID 发送 `/译图 单语 <任务ID>` 返回 2 张单语译图；
  - 译文为简体中文，页面分镜与画面保持原样。
- 测试：dev 环境 `73 passed, 1 skipped`，AstrBot 冒烟 `10 passed`，ruff 通过。

## 功能

- 引用含图消息发送 `/译图 [语言]` 提交翻译任务，立即返回任务回执；任务成功后自动把单语译图发回当前会话。
- `/译图 单语 [任务ID]`（别名 `/译图 译文 [任务ID]`）：手动获取单语译图。
- `/译图 双语 [任务ID]`：获取双语对照图。
- `/译图 状态 [任务ID]`：查看任务状态、阶段/进度、错误或结果摘要。
- `/译图 取消 [任务ID]`：取消排队或运行中的任务。
- 引用机器人回执消息时，以上 4 条可省略任务 ID；显式任务 ID 优先。
- 提交任务固定请求 `output=both`，因此任意已提交任务之后都能取回单语与双语结果。

## 安装

把本插件目录放到 AstrBot 的 `data/plugins/astrbot_plugin_linguagacha`（本仓库所在位置即可），在 AstrBot WebUI 的插件页重载插件，并在插件配置中填写翻译服务地址与令牌。

运行依赖只有 AstrBot 已使用的 `aiohttp>=3.9`。

## 配置

| 配置项 | 默认值 | 说明 |
|---|---|---|
| `service.base_url` | `http://100.87.49.15:9405` | LinguaGacha-Service 地址 |
| `service.token` | 空 | 服务 `SERVICE_TOKEN`，密钥字段，不写入日志/回复 |
| `service.default_language` | `ZH` | 未指定 `/译图` 语言时的目标语言代码 |
| `service.poll_interval_seconds` | `5` | 后台轮询间隔（秒），最小 1 |
| `service.poll_timeout_seconds` | `1860` | 插件侧等待上限（秒），应大于轮询间隔 |

支持的目标语言代码：`ZH`、`ZH-HANT`、`EN`、`JA`、`KO`、`RU`、`AR`、`DE`、`FR`、`PL`、`ES`、`IT`、`PT`、`HU`、`TR`、`TH`、`ID`、`VI`。也接受常用中文/英文别名（如 `日语`、`繁體中文`、`JA`、`english`、`traditional chinese`）。

## 指令

```text
/译图 [语言]              引用含图消息提交翻译
/译图 单语 [任务ID]       获取单语译图（别名：/译图 译文）
/译图 双语 [任务ID]       获取双语对照图
/译图 状态 [任务ID]       查看任务状态
/译图 取消 [任务ID]       取消任务
```

- 提交示例：在聊天中引用一条含图片的消息，发送 `/译图` 或 `/译图 日语`。
- 多张图片：被引用消息中的所有图片按原顺序作为一个任务上传。WebChat 引用含图消息时，若 AstrBot 未把图片带入引用链，插件会从 WebChat 历史附件中恢复被引用图片。
- 引用回执示例：引用机器人的“已提交译图任务”回执，发送 `/译图 状态`、`/译图 单语`、`/译图 双语` 或 `/译图 取消`，无需输入完整任务 ID。

## 运行说明

- 同一会话（`unified_msg_origin`）内不区分提交者：同会话成员都可以查询、取图或取消该会话的任务。
- 任务跟踪状态保存在内存中。插件或 AstrBot 重启后，进行中的任务可通过任务 ID 或引用旧回执执行 `/译图 状态`、`/译图 单语`、`/译图 双语`、`/译图 取消`，自动推送随进程结束。
- 任务失败、外部取消或等待超时会向会话发送简短提示；超时提示会附带手动取图命令。
- 服务端错误会转为可读提示：令牌无效、任务不存在或已过期、队列已满、图片超过大小限制、无法连接服务等。
- 目标服务使用 LinguaGacha-Service 的 `/v1/jobs`、文件下载与取消接口；上游版本升级后按服务 API 契约兼容。

## 开发与测试

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\ruff.exe check main.py linguagacha tests
```

AstrBot 导入冒烟测试使用 AstrBot 自己的虚拟环境（需要其中安装 astrbot）：

```powershell
D:\Projects\AstrBot\.venv\Scripts\python.exe -m pytest tests/test_main_smoke.py -q
```

业务测试不访问真实翻译服务，使用本地 aiohttp 测试服务端模拟接口。
