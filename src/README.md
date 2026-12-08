# O4 大促风格测试 × 惊喜盲盒原型（App）

## 目录结构

- `main.py`：FastAPI 主入口，单端口同时托管统一发奖接口、运营工作台接口与前后端页面。
- `core/draw_engine.py`：线程安全的原子发奖与统计状态机（支持并发锁控、每日重置、进行中热更新与幂等重试）。
- `core/validator.py`：确定性规则校验器（概率和、币种、IANA 时区偏移、多语言一致性、合规文案过滤）。
- `core/site_kb.py`：`sites.csv` 23 站点知识库、`catalog.csv` 60 商品目录与 2026 节点日历。
- `core/ai_config.py`：DeepSeek 一句话配置引擎（含离线兜底解析与日志 SHA-256 记录）。
- `core/ops_store.py`：草稿预览、确认生效、字段级 Diff、版本历史与一键回滚。
- `core/activity_catalog.py`：多活动目录、草稿与生效配置、参与人群、活动级统计及上下线核对。
- `static/`：消费者玩法页（`/`）与运营配置工作台（`/ops`）。
- `scripts/eval_runner.py`：批量生成 `06_需求评测集/inputs.json` 的 `eval_outputs/` 与 `ai_log/`。

## 一键启动（Windows / macOS / Linux）

```bash
pip install -r requirements.txt
# 可选模型配置（Windows PowerShell，密钥通过环境变量注入）
#   $env:DEEPSEEK_API_KEY="你的百炼密钥"
#   $env:DEEPSEEK_BASE_URL="https://dashscope.aliyuncs.com/compatible-mode/v1"
#   $env:DEEPSEEK_MODEL="qwen-plus"
#   $env:O4_RESET_TOKEN="可选重置口令"
python main.py
```

启动后访问：
- 消费者玩法页：`http://127.0.0.1:8000/`
- 运营配置台：`http://127.0.0.1:8000/ops`
- 健康检查：`http://127.0.0.1:8000/health`

`DEEPSEEK_*` 为历史变量名。以上配置调用阿里云百炼的通义千问 OpenAI 兼容接口。

运营台按活动保存草稿和生效配置。上线按活动时区和有效期开放参与，下线保留参与与发奖记录。受众支持全部用户、稳定的用户比例分流和指定用户 ID。根地址 `/` 和无活动作用域的赛题接口使用默认演示服务。
编辑页的「预览并试玩」会校验当前草稿并打开未上线预览。每次打开从独立库存和测试用户记录开始，模拟活动开放，保留草稿中配置的时间用于展示。试玩会话最多保留 30 分钟，正式活动从「打开正式活动」进入。

活动配置、操作记录和独立发奖状态保存在单实例 SQLite 数据库。Windows 默认路径为 `%LOCALAPPDATA%/O4/activities.sqlite3`，其他平台默认为用户目录下的 `O4/activities.sqlite3`。可用 `O4_ACTIVITY_STORE` 指定路径。参与人群使用本地演示的用户 ID，上线部署时应接入可信的登录身份。

## 并发与可靠性说明（对应 ENG-03）

- 本服务采用单进程内 `threading.RLock()` 原子保护 `core/draw_engine.py` 中的 `DrawEngine.draw()` 关键路径：读取时间窗口、检查 `user_draws`、随机抽档、判断 `per_user_wins`、判断并扣减 `issued`、计算 `remaining_chances` 在同一把锁内完成，避免先读后写的竞态超发与重复 `remaining_chances`。
- 发奖服务与大模型服务完全解耦：即使 `DEEPSEEK_API_KEY` 未设置或模型不可达，`/api/draw`、`/api/stats`、`/api/reset` 与消费者主流程依然正常运行。

## 运营台评测与回归

在资料包根目录使用已注入凭证的 PowerShell 运行下列命令。将新一轮写入单独的输出目录，核对 14 份配置、日志及活动热更新快照后，再整体替换对应提交文件。

```powershell
$env:DEEPSEEK_BASE_URL = 'https://dashscope.aliyuncs.com/compatible-mode/v1'
$env:DEEPSEEK_MODEL = 'qwen-plus'
py -3 submission/src/scripts/eval_runner.py --inputs 06_需求评测集/inputs.json --out-dir .pytest_cache/o4_new_trial --with-snapshots --workers 4
py -3 04_本地工具/submission_check.py .pytest_cache/o4_new_trial --inputs 06_需求评测集/inputs.json --eval-only
```

快照使用同一临时服务，经 `/api/draw` 完成 120 次参与，分别在热更新前后采集 `/api/stats`。按 `--snapshots-only` 可单独复跑已有评测输出对应的快照。

先写“场景、操作、预期、判定依据”，再在改动前跑出基线。修复后复跑原用例，并保留一个容易误判的对照场景。下面这轮用独立的内存目录，名单为测试 ID。库存用例将一个档位的中奖率固定为 100%，每次都能复现已发 1 份的状态。

| 场景 | 通过的证据 | 改动前 | 复测 |
|---|---|---|---|
| 人群 A、B 改为 A、C | 核对显示新增 1 人、移除 1 人，确认后 B 被拒绝、C 可参与 | 失败 | 通过 |
| 人群 A、B 改为 B、A | 参与资格一致，活动无需再次上线 | 失败 | 通过 |
| 已发 1 份，草稿库存改为 0 | 确认前显示出错档位和具体数量，拒绝发布并保留发放记录 | 失败 | 通过 |
| 活动结束时间在过去 | 确认前指出应修改结束时间，并拒绝发布 | 失败 | 通过 |
| 保存修改参与次数的草稿 | 保存后线上规则继续运行，确认后规则更新并保留统计 | 通过 | 通过 |
| 草稿更新后确认旧版本 | 提交被拒绝，活动保持草稿状态 | 通过 | 通过 |

在 `submission/src` 下运行以下命令复跑这 6 条。用例覆盖规则、状态和回归，界面文案及按钮通过浏览器操作核对。模型槽位准确率另用真实模型和有参考答案的需求集评估。

```powershell
py -3 -m pytest -q tests/test_ops_release_review.py
```

浏览器对照场景：先打开活动编辑页让页面保留该活动的状态，再从另一处保存库存低于已发量的草稿。从列表点「更新生效」，确认弹窗显示具体数量且确认键不可用，再点「去编辑」，检查编辑页也显示最新的库存问题。这个场景验证的是页面切换后的可见结果。
