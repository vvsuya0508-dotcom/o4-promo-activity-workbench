# O4 一键小游戏 · 跨境电商大促互动产品

面向多站点大促的互动活动原型。消费者端提供玩法、奖品信息和异常反馈。运营台支持一句话生成与修改、跨站点与跨节点复用、独立试玩和确认上线。统一发奖服务负责概率、库存、个人次数上限和统计对账。

## 在线体验

- 消费者做三题获得搭配，可换单品、按预算筛选、保存搭配卡，再开盒体验奖励反馈。 [打开消费者页](https://o4-promo-workbench-demo.pebblyglint33.chatgpt.site/)
- 运营可用一句话生成或修改草稿，核对补全值和差异，再试玩、发布或跨站点复用。 [打开运营配置台](https://o4-promo-workbench-demo.pebblyglint33.chatgpt.site/ops.html#config/new)
- 2 分 49 秒实操演示覆盖生成、发布、开盒、异常恢复、活动热更新、版本恢复和跨站复用。 [下载演示视频](https://github.com/vvsuya0508-dotcom/o4-promo-activity-workbench/releases/download/demo-2026-12-08/o4-demo.webm) · [查看发布页](https://github.com/vvsuya0508-dotcom/o4-promo-activity-workbench/releases/tag/demo-2026-12-08)

在线版使用示例配置规则，库存与操作记录保存在当前浏览器。体验无需登录或填写 API Key，演示奖品不可兑付。

| 消费者穿搭结果 | 运营草稿核对 |
| --- | --- |
| <img src="screenshots/consumer_look.png" width="280" alt="手机端搭配结果"> | <img src="screenshots/ops_diff.png" width="560" alt="运营核对头奖库存变更前后的差异"> |

## 本地开发

以 Windows 和 Python 3.12 为例，在仓库根目录运行：

```powershell
cd src
py -3 -m pip install -r requirements.txt
py -3 main.py
```

- [消费者页](http://127.0.0.1:8000/)
- [运营配置台](http://127.0.0.1:8000/ops)

消费者、发奖和运营台的本地解析可直接体验。真实模型调用通过环境变量启用。`DEEPSEEK_*` 是历史变量名，可配置为阿里云百炼的 `qwen-plus`，设置方式见 [运行说明](src/README.md)。

## 设计与验证

- 玩法、运营流程和浏览器验收见 [方案报告](方案报告.md)、[玩法设计卡](design_card.md)与[证据索引](evidence.json)。产品需求及迭代依据见 [PRD](src/docs/PRD.md) 和[运营台迭代记录](src/docs/ops_iteration_prd.md)。
- 14 条赛题配置由 qwen-plus 重新生成，最终输出和原始模型响应一起归档。逐字段复核覆盖生成、精确修改、跨站复用和异常处理，完整提交自检为 0 错误、0 提示。
- 官方 Checker 的正式概率场景完成了 25,000 次有效抽奖，严格概率场景完成了 100,000 次。 [发奖自测报告](checker_report.json) · [验收配置](base_config.json)
- 在 `src` 目录运行 `py -3 -m pytest -q` 可重跑本地回归。真实模型用例需按迭代记录中的步骤单独启用。
