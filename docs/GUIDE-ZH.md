# 天象量化 · 次日补电风险、碳预算与 ESG

**[查看交互结果](https://heronlantern-pua.github.io/AtmosQuant/docs/results.html?lang=zh#power)** · [两个项目的研究逻辑原图](https://github.com/heronlantern-pua/AtmosQuant/blob/main/docs/research-flow.webp) · [英文项目摘要](https://github.com/heronlantern-pua/AtmosQuant/blob/main/docs/AtmosQuant_Project_Summary.pdf) · [移峰模拟](https://heronlantern-pua.github.io/AtmosQuant-Risk/#case=joint&mw=20&plan=shifted&lang=zh&view=esg)

## 窗口缩短后，哪些日期更容易超限？

把 360 天账单窗口缩短到 60 天，1,461 天中准备金不足的天数从 193 天降到 190 天。分组后，443 个低风速日中超限次数从 **150 次增至 164 次**，其余 1,018 天则从 **43 次降到 26 次**。只看总体会忽略两个方向相反的变化。

[![深色为 360 天窗口，绿色为 60 天窗口。虚线是 5% 的预期超限率。](power-results.svg)](https://heronlantern-pua.github.io/AtmosQuant/docs/results.html?lang=zh#power)

[切换准备金窗口](https://heronlantern-pua.github.io/AtmosQuant/docs/results.html?lang=zh#power) · [按年份查看移峰结果](https://heronlantern-pua.github.io/AtmosQuant/docs/results.html?lang=zh&year=2022#power) · [核对分组数据](observed.json)

## 从 ETF 预测到购电风控

[三只 ETF 的对照实验](https://github.com/heronlantern-pua/AtmosQuant/blob/main/docs/README.zh-CN.md)没有发现天气能稳定改善收益预测。换成售电公司，风速和日照直接影响发电量。假设用户已经同意把部分晚间用电移到中午，碰上阴天，原本指望光伏覆盖的用电缺口要花多少钱补上？

我们用丹麦西部的历史电价和发电量做了回测。2022 年，每天移峰 12 MWh，模拟电费平均少了 858 欧元，购电产生的估算排放却每天多了 112 公斤二氧化碳。2023 年，同样的安排让两项指标都下降了。购电模型单独计算成本和排放，不使用 ETF 预测值。

另一个实验用人民币计价，模拟高温、弱风和低光照同时发生的一天。固定 20 MW 的价格保护容量，用随机种子 1729 生成 1,000 条配对路径。移峰 12 MWh 后，增购电力排放的第 95 百分位从 231.9579 降至 226.9979 tCO₂e，最贵 5% 情景的平均成本从 298,111.66 升至 299,476.80 元。五场景评估要求人工复核。

[联测脚本](../verify_controls.py)使用临时 SQLite 库和 Flask 测试客户端，复核 [7 个接口用例和 3 个不合规方案](control-checks.json)。将两个项目放在同一父目录下，在本项目根目录运行 `python -m pip install -r ../AtmosQuant/requirements.txt` 和 `python verify_controls.py ../AtmosQuant`。试点表仅提供[空白模板和验收口径](PILOT.md)，没有企业部署、评级或实际减排结论。

## 用实际电网数据回看四年采购风险

[历史回放](https://heronlantern-pua.github.io/AtmosQuant-Risk/history.html) · [月度表](months.csv) · [计算方法](FIELD-STUDY.md) · [深圳 ETF 长期检验](https://heronlantern-pua.github.io/AtmosQuant/history.html)

使用丹麦西部 DK1 区域 2019–2024 年的 52,608 小时电价、负荷和风光出力，按区域规模的 1% 构造假设采购组合。2021 年起，每天只使用截至 30 天前的账单估算风险。360 天窗口的成本风险线在 1,461 天内被突破 193 次，60 天窗口为 190 次。两者都明显偏离名义 5% 的超限率。

按 2019 至 2020 年比隆附近的日均风速下四分位数（3.23 米/秒）分组，360 天窗口在 443 个低风速日中有 150 天超限（33.9%），其余 1,018 天中有 43 天超限（4.2%）。这里用的是交付当天的风速，只能事后归类。[分组数据](observed.json)

评估移峰时，每天把晚间的 12 MWh 转到中午，扣除 96 欧元补偿，日均采购成本下降约 466 欧元。排放计算采用 Energinet 的最终电网平均因子，测试期剔除两天缺失值后，有 611 天同时降成本和降排放。区域数据无法代替企业电表、授权文件或真实合同。该案例仅计算新增购电带来的二氧化碳排放。

<details>
<summary>展开查看历史回放中的成本与碳排放</summary>

[![成本超限与碳排放摘要](history-zh.jpg)](history-zh.jpg)

</details>

用 Python 3.12 在项目根目录运行 `python -m risk.observed --fetch --check`。真实响应和逐日账本留在本地。复核时运行 `python -m risk.observed --out runs/cached --check` 即可使用缓存。

## 用 Python 和 SQL 核对风险准备金

2023 年，360 天窗口一次都没有超限，但每天平均预留约 16.68 万欧元，60 天窗口约 8.77 万欧元。为了同时衡量资金闲置和准备金不足，[年度报告](COVERAGE.md) 列出超限次数及 95% 分位数损失。每少预留 1 欧元，损失计 0.95，每多留 1 欧元，损失计 0.05。这是比较预测的评分，不能直接当作财务支出。

在项目根目录运行 `python -m risk.coverage`，无需下载原始数据。[Python](../risk/coverage.py) 核对每月天数、成本和排放汇总，[SQLite](../risk/coverage.sql) 生成风险排序及年度移峰对照。用 SQLite 打开 `runs/coverage/coverage.sqlite`，按年查看成本和排放是否同向变化。

```sql
SELECT year, days, co2_days, ROUND(eur_per_day, 2) AS cost_change,
       ROUND(tonnes_per_complete_day, 4) AS co2_change, both_days
FROM annual_shift ORDER BY year;
```

2022 年，移峰后日均节省约 858 欧元，但碳数据完整日的日均排放增加约 0.1123 吨。成本统计保留所有 1,461 天，排放和双降占比只使用 1,459 个完整日。

在生成逐日账本后运行 `python -m risk.coverage --daily runs/history/daily.csv --out runs/audit`。程序会核对 30 天滞后，并对具有完整历史窗口的日期重新计算准备金。`episodes.csv` 记录连续超限，`persistence.csv` 比较前一日是否超限时次日的超限频率，`outcomes.csv` 按风速组列出降成本和减排组合。最长的 360 天窗口超限事件为 2022 年 3 月 1 至 9 日，其中有 8 个低风速日。这一统计描述历史上的共同出现情况，无法单独证明因果关系。再次运行时用 `--out` 指定新目录。

## 原有人民币合成压力测试

[项目首页](../README.md) · [模型推导](MODEL.md) · [数据和部署](OPERATIONS.md) · [多次复算结果](stability.csv)

## 晚高峰的 12 兆瓦时移到中午，合算吗？

明天如果高温、风小、光照弱同时发生，空调负荷会上升，风光出力可能下降。已经签好的供电合同能覆盖多少需求？推迟或提前部分用电能否降低补电排放？保护多少兆瓦的采购价格，才有机会同时满足成本和碳预算？

本项目让两类措施接受同一组气象冲击。**价格保护**影响实际补电的付款方式，**用户自愿移峰**改变购电发生的时段。每次调整后，页面同步检查最贵的 5% 模拟日平均成本和排放的第 95 百分位。

<details>
<summary>展开查看 20 MW 价格保护下的移峰方案</summary>

![复合天气下的移峰方案和成本碳预算检查](dashboard-zh.jpg)

</details>

## 复现一次采购评审

1. 用浏览器打开仓库根目录的 `index.html`。默认选中“复合压力”和“原用电计划”。气温提高 3°C，风速缩至 55%，辐照缩至 35%。每种天气模拟 1,000 条日内路径。
2. 选择“查看无保护方案”。最贵的 5% 模拟日平均补电成本约为 36.65 万元。把保护容量调回 20 MW，这个数降到 29.81 万元。价格保护并没有改变碳排放，原计划仍然超过 230 吨的日碳预算。
3. 选择“负荷移峰”，再点最下方的“ESG”。系统将 18 至 20 时开始的三个小时各移出 4 MW，转到 11 至 13 时开始的三个小时。全天用电量相同，用户获得 960 元补偿。查看排放和成本分别如何变化。
4. 把滑块调到 19 MW。此时财务限额失守，移峰效果依然存在。再切换天气看缺口曲线。“最高 ES”和“最高排放 P95”始终取五种天气中的最差值。
5. 返回原计划，打开“事后复盘”。冻结的价格保护方案不会随滑块改变。这里的合成表计仅对应原计划，移峰后的实际结算需要另一份交付记录。

## 解读同一组模拟数据

| 指标 | 原计划，20 MW 保护 | 移峰后，20 MW 保护 |
|---|---:|---:|
| 基准天气预计补电成本，元 | 97,205.82 | 95,895.70 |
| 复合天气预计补电成本，元 | 254,285.22 | 255,699.74 |
| 最高日成本 ES95，元 | 298,111.66 | 299,476.80 |
| 复合天气日成本超过 30 万元的模拟比例 | 1.70% | 2.00% |
| 复合天气平均补电排放，tCO₂e | 210.0373 | 205.0773 |
| 最高日排放 P95，tCO₂e | 231.9579 | 226.9979 |
| 成本、碳预算是否同时通过 | 否，碳预算超限 | 是，待人工复核 |

这组实验中，移峰将基准天气的预计成本降低 1,310.12 元，却把复合天气的尾部成本提高了 1,365.14 元。中午如果光照不足且制冷需求旺盛，多出来的用电也要从现货市场购买。按一种天气的节约额作决策容易漏掉这部分风险。

## 一个容量在五次复算中通过了几次？

[在总平台复算](https://heronlantern-pua.github.io/AtmosQuant/#risk?case=joint&mw=21&plan=shifted&lang=zh)。先选“10,000 条路径”，再点“复算 5 组”。调节容量滑块，表格会用相同的模拟结果重算通过次数。独立风控站保留种子 1729 的单次结果。

| 每种天气的路径数 | 用于计算 ES 的尾部样本 | 移峰 20 MW | 移峰 21 MW | 移峰 22 MW |
| ---: | ---: | ---: | ---: | ---: |
| 1,000 | 50 | 1/5 | 1/5 | 5/5 |
| 10,000 | 500 | 0/5 | 4/5 | 5/5 |

表中每列固定一个容量，逐次检查两项限额。同一组里可以有几个容量都合格，系统只会选出其中基准成本最低的一档。每组 1 万条路径时，种子 1732 给出的 21 MW 最高 ES 是 300,710.55 元，超过限额 710.55 元。其余四组均通过。五组都用同一个模拟交付日，不能把通过次数换算成未来履约概率。

执行 `python -m risk.stability` 可重建[逐组记录](stability.csv)。每个种子的一万条路径包含对应短实验的前一千条。

## 碳中和与 ESG 如何参与筛选

| 维度 | 在程序中执行的约束 | 还需要的真实材料 |
|---|---|---|
| E 环境 | 每小时额外购电量乘对应排放因子。逐日汇总后，比较五种情景中最高的排放 P95 与碳预算。内部碳价按 95 元/吨参与排序。 | 区域和年份适用的因子、核算边界、购电属性凭证 |
| S 社会 | 移入和移出均不得突破用户同意容量。不得挤占受保护负荷。全日用电量守恒，补偿按转移电量计算一次。 | 真实授权、关键负荷清单、履约电表和补偿凭证 |
| G 治理 | 成本和碳预算逐项判断。全部不合格时给出上报状态。保存输入指纹、模型参数、方案对比与复盘记录。 | 独立审批、数据版本、预报发布时间和实际执行留痕 |

这里只估算额外补电的排放，未覆盖长协电、输配损耗和企业完整排放边界，也没有抵消或移除。移峰后的模拟排放依然为正。该工具可辅助讨论碳中和路径，无法据此证明企业实现了碳中和，亦不能替代正式 ESG 披露。示例中的用户授权额度和补偿均为合成假设。

## 在自己的电脑上运行

下载仓库 ZIP 并解压。直接查看演示不需要安装 Python。重新计算时，在仓库根目录打开终端，使用 Python 3.12。Windows 可将 `python` 换成 `py -3.12`。无第三方运行依赖。

```sh
python -m risk --meter examples/meter.csv --out runs/demo --check
python -m risk --paths 10000 --out runs/large --check
python -m unittest discover -s tests -v
```

打开 `runs/demo/index.html` 可以看到自己的运行结果。重复运行时换一个输出目录，保护历史记录。若要接入企业数据，请将文件放入本地 `private/`，沿用 `examples/` 中的表头。小时为北京时间 00 至 23 点，缺行、重复、缺失值、越界值及未经同意的移峰都会报错。只传 `--input` 时仅计算财务风险。

```sh
python -m risk --input private/day.csv --flex private/flex.csv --limit 300000 --carbon-budget 230 --out runs/newday --check
```

返回 `REVIEW` 表示有待复核的方案。返回 `ESCALATE` 时应重新审查负荷、报价和限额。使用 `--check` 时，没有可行方案返回退出码 3，输入错误返回 2。程序不会自动交易、控制用户负荷或提交碳核算报告。

[操作手册](OPERATIONS.md) 还提供了可选的气象预报接口、跨日辐照对齐规则和锁定原方案后的结算命令。真实接入前需校准天气误差、负荷弹性、区域价格形成机制和合约条款。
