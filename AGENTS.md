# AGENTS.md

AstrBot 插件：通过 `/译图` 指令调用 LinguaGacha-Service 翻译聊天图片。`main.py` 是 AstrBot 入口（继承 `Star`），业务逻辑在 `linguagacha/` 包，单测不导入 `main.py`。

仓库：<https://github.com/FFFold/astrbot_plugin_linguagacha>。当前版本 `0.1.1`，适配 LinguaGacha-Service `0.157.0`（`/v1` 接口契约与 `0.155.0` 一致）；本地 AstrBot 4.30.5 + WebChat 两页漫画端到端验证通过，dev 测试 `73 passed, 1 skipped`，AstrBot 冒烟 `10 passed`。

## 命令（PowerShell，插件仓库根）

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\ruff.exe check main.py linguagacha tests
D:\Projects\AstrBot\.venv\Scripts\python.exe -m pytest tests/test_main_smoke.py -q
```

- 环境：`uv sync --all-groups` 创建 `.venv`（含 pytest/pytest-asyncio/ruff）。
- 业务测试用插件 `.venv`，不访问真实服务；AstrBot 导入冒烟用 `D:\Projects\AstrBot\.venv`（含 astrbot）。
- 不要用 AstrBot `command_group` 注册 `/译图` 子命令：`/译图 日语` 的语言参数不是已注册子命令；统一用单个 `@filter.command("译图")` + `GreedyStr` 手动分派。

## 关键架构

- `main.py`：仅 AstrBot 适配（注册 `/译图`、读取引用 `Reply` 的文本/图片、WebChat 引用图片时从历史附件恢复、调用业务接口、发送消息/图片组件、启动/停止 tracker）。
- `linguagacha/config.py`：`PluginConfig.from_dict` 读嵌套 `service.*` 配置并做默认/范围修正。
- `linguagacha/language.py`：18 个服务端目标语言代码与中英文别名解析。
- `linguagacha/models.py`：`JobInfo` / `ResultFile` 冻结数据模型。
- `linguagacha/client.py`：aiohttp 客户端（提交/查询/取消/下载），统一把 HTTP/网络错误转 `ServiceError`。
- `linguagacha/receipt.py`：回执、状态、错误文案与任务 ID 正则提取。
- `linguagacha/commands.py`：把 `/译图` 剩余参数解析为 `SubmitAction`/`FetchAction`/`StatusAction`/`CancelAction`，保留词单语、译文、双语、状态、取消。
- `linguagacha/tracker.py`：内存任务表 + 后台轮询；成功下载 `translated` 推送，失败/取消/超时通知，临时错误重试到超时，`stop()` 取消任务。
- 提交固定 `output=both`、`include_glossary=false`；发送图片用 `Comp.Image.fromBytes`，不落临时文件。
- 配置 `service.token` 必须保持 `secret: true`；日志/回复不得输出令牌。任务不持久化，重启不恢复轮询。

## 约定

- 修改 `_conf_schema.json` 后在 AstrBot WebUI 重载插件生效。
- 版本号在 `metadata.yaml` / `pyproject.toml` 保持一致。
- 测试断言行为，不访问真实 n100-server；需要请求验证时用 aiohttp 测试服务端。
