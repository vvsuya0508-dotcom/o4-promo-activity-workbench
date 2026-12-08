# The Style Edit 玩法设计卡

玩法类型为导购测试（`quiz`）。可启动服务打开消费者页，使用 [默认演示配置](src/data/default_config.json)。

## 1 目标用户与场景

为大促期间想根据场合快速挑衣服、又没有具体购物清单的消费者设计。用户从通勤、聚会、周末或旅行中选一个情境，再细化颜色与气质。

证据见 [375px 首屏](screenshots/consumer_first.png)。

## 2 核心玩法与一轮流程

1. 完成三个穿搭选择。
2. 查看推荐搭配，用预算筛选或换单品，并保存搭配卡。
3. 自愿使用一次机会开盒，查看奖品或未中奖反馈。

证据见 [搭配结果](screenshots/consumer_look.png)与[开盒结果](screenshots/consumer_win.png)。

## 3 吸引力来源

每次选择都会决定具体的搭配。用户可以换掉不喜欢的一件，也可以换整套。预算筛选展示满足上限的组合，可按总价排序。同一轮即使不开盒，也可以保存穿搭卡。

证据见 [搭配结果与换装入口](screenshots/consumer_look.png)。

## 4 奖励设计

默认活动设置 30 英镑券、10 英镑券、免运费和 100 积分，概率分别为 1%、5%、20% 和 30%。运营可按各站点的预算和实际名额调整。服饰搭配独立于奖励，未中奖时仍可保留搭配。

证据见 [默认活动配置](src/data/default_config.json)与[未中奖反馈](screenshots/consumer_no_prize.png)。

## 5 结果反馈与情绪承接

中奖反馈展示奖品本身和使用说明。未中奖时保留搭配方案。次数用完后按钮禁用，名额耗尽时可在规则中看到库存状态。

证据见 [中奖](screenshots/consumer_win.png)、[次数用完](screenshots/consumer_no_chances.png)和[库存耗尽](screenshots/consumer_sold_out.png)。

## 6 回访与分享

用户可为了不同场合做另一套穿搭，保存图片后可自行发送。支持设备分享能力时，页面提供系统分享入口。活动可由运营设为按天重置基础次数。

证据见 [搭配与保存入口](screenshots/consumer_look.png)和[消费者交互](src/static/style-edit/consumer.js)。

## 7 公平与透明

规则弹窗公示配置中的概率、总名额和剩余库存。消费者在点击开盒前就可查阅。发奖由服务根据配置和实际参与数据判定。

证据见 [概率和库存](screenshots/consumer_odds.png)。

## 8 异常与边界状态

开盒响应返回前按钮禁用。若响应丢失，可查询该次记录，重新确认时沿用同一请求编号。活动未开始或已结束时明确提示。375px 下可完成选择与开盒。

证据见 [响应异常](screenshots/consumer_network.png)、[开盒中](screenshots/consumer_loading.png)与[活动已结束](screenshots/consumer_ended.png)。

## 与常见玩法的差异

用户先得到可以修改和保存的搭配，开盒是下一步的可选动作。预算和排序在推荐结果里直接可用。见 [搭配结果](screenshots/consumer_look.png)。
