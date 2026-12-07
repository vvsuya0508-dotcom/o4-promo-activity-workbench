# O4 一键小游戏 · 跨境电商大促互动产品

面向多站点大促的互动活动原型。消费者端提供玩法、奖品信息和异常反馈。运营台支持一句话生成与修改、跨站点与跨节点复用、独立试玩和确认上线。统一发奖服务负责概率、库存、个人次数上限和统计对账。

## 在线体验

- [消费者页 · The Style Edit](https://o4-promo-workbench-demo.pebblyglint33.chatgpt.site/) — 做三题获得搭配，换单品、保存搭配卡，再开盒查看库存变化。
- [运营配置台](https://o4-promo-workbench-demo.pebblyglint33.chatgpt.site/ops.html#config/new) — 用示例需求生成草稿，查看校验和补全，再打开消费者试玩。

在线版使用示例配置规则，库存与操作记录保存在当前浏览器。体验无需登录或填写 API Key，演示奖品不可兑付。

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

- [产品需求](src/docs/PRD.md) 与 [运营台迭代记录](src/docs/ops_iteration_prd.md) 说明了流程、验收用例和迭代依据。
- 赛题 14 条配置产物通过格式自检。一句话修改的 3 条定向真实模型用例全部通过，具体输入和判定依据见迭代记录。
- [发奖自测报告](checker_report.json) 对应 [验收配置](base_config.json)。官方 Checker 的概率场景包含 25,000 次有效抽奖。
- 在 `src` 目录运行 `py -3 -m pytest -q` 可重跑本地回归。真实模型用例需按迭代记录中的步骤单独启用。
