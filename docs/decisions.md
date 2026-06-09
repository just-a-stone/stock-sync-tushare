# 设计决策记录

本文记录当前已经确认的设计决策，后续如果修改，应追加新的决策项，而不是静默覆盖历史背景。

## 已确认决策

### 1. 项目定位

第一阶段按 **单机个人研究库** 设计，但同步可靠性按长期运行标准处理。

### 2. 首期数据范围

首期只做 A 股日频核心数据：

- `stock_basic`
- `trade_cal`
- `daily`
- `adj_factor`
- `daily_basic`

暂不做分钟线、财务报表、指数、资金流、港美股、基金和 Parquet 归档。

### 3. 日期类型

数据库中的日期字段统一使用 `DATE` 类型。Tushare API 请求仍使用 `YYYYMMDD` 字符串。

### 4. 写入策略

行情数据使用按交易日先删后插：

- `daily`
- `adj_factor`
- `daily_basic`

其他全量快照表使用整表覆盖刷新：

- `stock_basic`
- `trade_cal`

### 5. 行情同步粒度

行情类数据统一按单个交易日同步。一张表、一个交易日是最小任务单元。

### 6. 同步状态粒度

同步状态按 `table_name + trade_date` 记录。

### 7. 空结果语义

交易日行情接口返回空 DataFrame 不算成功，标记为 `waiting_data` 或 `failed`，后续重试。

### 8. 调度形态

首期采用 CLI + cron。CLI 负责执行任务，cron 或后续调度器负责任务编排。

### 9. 技术栈

首期使用：

- Python
- SQLAlchemy Core
- psycopg
- Typer
- PostgreSQL + TimescaleDB

### 10. 历史回填起点

历史行情默认回填起点为 `2000-01-01`。

### 11. 回填失败策略

回填任务失败即停止。

### 12. 回填重跑策略

回填默认跳过已 `success` 的日期，支持 `--force` 强制重刷。

### 13. 跨表同步顺序

单表同步模块内部不固定 `daily`、`adj_factor`、`daily_basic` 的顺序。顺序由 CLI 聚合命令、cron 或后续调度器编排。

### 14. 完整性检查

需要提供交易日完整性检查和缺口检查，用于判断某交易日三张行情表是否均已成功。

### 15. PostgreSQL schema

首期只使用一个 schema，默认 `public`。

### 16. 表名

业务表名直接使用 Tushare 接口名。

### 17. 字段命名

字段名沿用 Tushare 原始字段名。日期字段转 `DATE`。业务表不增加 `created_at` 或 `updated_at`。

### 18. 行情唯一约束

行情表保留唯一约束：

```sql
UNIQUE (ts_code, trade_date)
```

### 19. TimescaleDB hypertable

`daily`、`adj_factor`、`daily_basic` 都建成 TimescaleDB hypertable。

时间列为 `trade_date`，chunk interval 为 6 months。

### 20. TimescaleDB 压缩

三张日频 hypertable 启用 30 天后自动压缩。

压缩策略：

- `segmentby = ts_code`
- `orderby = trade_date DESC`

### 21. 重刷压缩区间

默认不自动解压压缩 chunk。只有显式传入 `--decompress` 才允许重刷已压缩区间。

### 22. 配置管理

使用 `.env` + 环境变量。`.env` 不提交，代码统一读取环境变量。

### 23. 限速策略

首期采用固定 sleep + retry，不做令牌桶。

### 23a. Tushare 限频退避

Tushare 上游会在高频或并发请求下返回 `rate limited` / `Please reduce the concurrency`。`TushareClient` 现在统一做三层保护：

- 共享客户端内按 `api_name` 使用进程本地锁串行化同接口 HTTP 请求；不同接口仍可并行，匹配 Tushare 按接口限制并发的行为。
- 普通失败继续使用 `STOCK_SYNC_RETRY_WAIT_SECONDS`。
- 限频语义失败识别为 `TushareRateLimitError`，使用更长的 `STOCK_SYNC_RATE_LIMIT_RETRY_WAIT_SECONDS` 后再重试。

仍不引入 Redis、令牌桶或跨进程协调；Kestra 示例 workflow 可把 concurrency 限制为 1，当前问题主要来自单进程内同接口请求节奏和上游临时限频。

### 24. 字段校验

做严格字段校验：

- 缺字段失败。
- 多字段忽略并记录 warning。

### 25. 数据质量校验

做轻量数据质量校验，不做自动修正或填补。

### 26. stock_basic 刷新策略

`stock_basic` 使用覆盖全量刷新。

### 27. stock_basic 全量范围

`stock_basic` 覆盖刷新必须包含 `L + D + P` 多状态，避免退市股票基础信息缺失。

### 28. THS 资金流向纳入日频市场表

`moneyflow_ths`、`moneyflow_cnt_ths`、`moneyflow_ind_ths` 按单交易日同步，写入策略、状态粒度、回填语义和压缩区间重刷策略与 `daily`、`adj_factor`、`daily_basic` 保持一致。

### 29. 市场日完整性范围扩展

完整市场日从三张行情表扩展为六张日频市场表：

- `daily`
- `adj_factor`
- `daily_basic`
- `moneyflow_ths`
- `moneyflow_cnt_ths`
- `moneyflow_ind_ths`

`status`、`gaps --all-market-tables` 和默认 `check-consistency` 都按这个范围判断。

三张资金流向表从各自最早已验证有数据的日期起参与完整性判断：`moneyflow_ths` 从 `2024-12-19`，`moneyflow_cnt_ths` 和 `moneyflow_ind_ths` 从 `2024-09-10`；早于各自日期的状态显示为 `n/a`，不计入缺口。

### 28. trade_cal 刷新策略

`trade_cal` 使用指定范围整表覆盖刷新。

默认范围为 `1990-01-01` 到 `2035-12-31`。

### 29. 初始化依赖

行情回填前必须有 `trade_cal`。`stock_basic` 缺失只 warning，不阻断行情同步。

### 30. 日期选择

CLI 支持：

- `--date YYYY-MM-DD`
- `--latest-open`

### 31. 单日同步跳过策略

单日同步默认跳过已 `success` 的日期。需要重刷时使用 `--force`。

### 32. 日志策略

接入结构化日志和文件轮转。

### 33. 日志与数据库边界

数据库保存任务最终状态和最后错误，JSONL 文件日志保存详细执行过程。

### 34. 告警策略

首期不接外部告警，只通过退出码、日志、状态命令和数据库状态暴露失败。

### 35. 文档沉淀

已确认的同步方案整理成项目文档：

- `README.md`
- `docs/design.md`
- `docs/decisions.md`

## 实现层补充决策

### 36. 目录布局

采用：

```text
stock_sync/
  cli/
  sync/
  db/
  tushare/
  config.py
```

### 37. Schema 管理

使用纯 SQL 文件管理 schema，由 `init-db` 执行。不使用 ORM 自动建表、Alembic 或 pandas `to_sql` 推断表结构。

### 38. status 字段类型

数据库 `status` 字段使用 `VARCHAR(20)`，Python 侧使用 `Enum`。

### 39. 状态模型

去掉 `pending`，采用五状态模型：

- `running`
- `success`
- `failed`
- `waiting_data`
- `skipped`

缺失状态记录表示未执行或未初始化。

### 40. running 卡死处理

任务启动时按目标表把卡死的 `running` 重置为 `failed`，避免上次进程异常退出后长期占用运行态。

### 41. sync_run 粒度

一次 CLI 调用写一条 `sync_run` 记录。

### 42. 事务边界

sync 模块内部持有事务。CLI 不负责拼接业务事务。

### 43. 重试与 sleep 位置

Tushare 请求重试和请求后 sleep 封装在 `TushareClient` 内部。

### 44. Config 传递

配置使用模块级单例。

### 45. 表字段确认方式

先跑真实 Tushare API 验证字段，再写 DDL 和 `expected_columns`。数值字段默认使用 `NUMERIC`。

### 46. 校验失败行为

校验失败抛自定义异常，由顶层 CLI 捕获并负责写状态、日志和非零退出码。

### 47. 压缩 chunk 重刷

检测到目标区间包含压缩 chunk 时默认报错。显式传入 `--decompress` 才允许处理，不主动重压缩。

### 48. 日志库

使用 Python 标准库 `logging`，文件 + 控制台双输出。

### 49. 测试策略

测试使用真实 Tushare token + 真实 PostgreSQL/TimescaleDB，由 `.env.test` 驱动，避免误用本地运行的 `.env`。

### 50. Tushare HTTP 转发接口

访问 Tushare API 需要经过 HTTP 转发接口。配置项为 `TUSHARE_API_URL`，公开版默认示例为 `https://your-tushare-forwarder.example.com/api/tushare`，实际运行时必须替换为自己的转发服务。

### 51. 市场表注册表 (`MarketDataset`)

引入 `stock_sync/sync/datasets.py`，用 `MarketDataset` dataclass 描述每张行情表（name、api_name、start_date、expected_columns、date_columns、unique_keys、nonnegative_columns），以 `MARKET_DATASETS` dict 作为唯一注册点。

迁移前新增一张行情表要改 ~8 处分散常量与并行函数：`tushare/client.py` 的 `fetch_X`、`tushare/fields.py` 的 `EXPECTED_COLUMNS` / `DATE_COLUMNS`、`sync/validation.py` 的 `UNIQUE_KEYS` / `NONNEGATIVE_COLUMNS`、`sync/status.py` 的 `MARKET_TABLES` / `MARKET_TABLE_START_DATES` / `MarketDayStatus` 字段 / SQL JOIN、`sync/market.py` 的 `sync_X`、`sync/backfill.py` 的 `backfill_X`、`cli/main.py` 的 `sync-X` 与 `backfill-X`。维护成本随表数线性增长，且容易遗漏。

迁移后这些散点常量与 SQL JOIN 均从 `MARKET_DATASETS` 派生，CLI 命令由注册循环生成；新增一张行情表只需改两处：`datasets.py` 加一条记录，`db/schema.sql` 加表 DDL（含 hypertable 与压缩策略）。

非行情表（`stock_basic`、`trade_cal`）不进入 registry：写策略（`TRUNCATE`）与生命周期与行情表不同，强行抽象会模糊语义。

迁移采用绞杀者模式分七步落地，每步独立可合入；详见迁移 PR 的提交链。原 `fetch_X` / `sync_X` / `backfill_X` 顶层函数与各 CLI 命令名保留为薄壳，避免破坏 Kestra workflow、文档示例和现有测试。

### 52. 回填表间并行 (`backfill-all`)

`backfill_all_market_tables` 使用 `ThreadPoolExecutor(max_workers=len(MARKET_DATASETS))`，6 张行情表各占一个 worker 并行回填。每个 worker 共用调用方的 `SyncContext`（共享 Engine 池与 `TushareClient`），但各自创建独立的 `sync_run` 行，写入互不重叠的市场表与 `sync_task_state` 行；SQLAlchemy `Engine` 与 `requests.Session` 都是线程安全的，所以共享 ctx 不会产生 race。

单表内仍按 trade_date 顺序串行，以保留 hypertable 写入局部性。`reset_running_tasks` 仍按表粒度生效，互不干扰。

Kestra `concurrency: { limit: 1, behavior: QUEUE }` 防止两次 `backfill-all` 同时运行，所以"同表不并发"的前提仍然成立。

### 53. SyncContext 依赖容器

`sync_market_table` / `backfill_market_table` / `refresh_trade_cal` / `refresh_stock_basic` / `check_consistency` 原本各自接收 `settings | None`、`engine | None`、`client | None` 三个可选 kwargs，每个函数都重复 `settings or get_settings()` / `engine or create_db_engine(...)` / `client or TushareClient(...)` 的样板。

引入 `stock_sync/sync/context.py:SyncContext` 后，这三个依赖打包成一个 dataclass，函数签名收敛为单一 `ctx: SyncContext | None = None`。`SyncContext.default()` 提供懒构造。`backfill_market_table` 将 ctx 透传给 `sync_market_table`，不再三个一组反复转发。

测试 fixture 新增 session 级 `ctx`；需要 fake client 的测试就地构造 `SyncContext(settings=..., engine=..., client=FakeMarketClient(...))`。

### 54. TaskStatus 与 schema.sql CHECK 自动对齐

`stock_sync/db/schema.sql` 中两处 `CHECK (status IN (...))` 改用 `{STATUS_VALUES}` 占位符。`stock_sync/db/schema.py:load_schema_sql()` 在 `init-db` 时从 `TaskStatus` enum 拼接出值列表填入。

新增一个生命周期状态只需在 `task_status.py` 增加 enum 成员，schema 自动同步，无须手工保持两处一致。

### 55. 结构化 timing 指标

`sync_market_table_success` / `backfill_market_table_success` / `refresh_trade_cal_success` / `refresh_stock_basic_success` 日志的 `extra` 中新增 `duration_seconds` 字段；行情表与 refresh 路径另带 `api_latency_ms`（包裹 `client.fetch_*` 调用，含 `request_sleep_seconds`）和 `db_write_latency_ms`（包裹 DELETE/INSERT 或 TRUNCATE/INSERT 的 `engine.begin()` 事务块）。

测量通过 `stock_sync/sync/timing.py` 的 `elapsed_seconds()` / `elapsed_ms()` 包裹 `time.perf_counter()`，避免在每个调用点散落计时样板。为 Prometheus / Grafana 后续按表名 + 事件名聚合预留字段，但当前只写入结构化日志，不引入指标后端。

### 56. 统一 `sync` / `backfill` 命令 + `--table` 选项

`stock-sync sync --table TABLE --date DATE` 与 `stock-sync backfill --table TABLE --start --end` 与原 12 个显式 `sync-X` / `backfill-X` 命令并存。新命令复用 `_run_sync` / `_run_backfill` helper，`_resolve_dataset` 校验 `--table` 必须落在 `MARKET_DATASETS` 内。

保留显式命令是为了不破坏 Kestra workflow（`stock_sync_daily.yml` 调用 `sync-daily` / `sync-adj-factor` 等）以及现有运维脚本和文档示例；统一命令面向交互式调用或新流水线。两套命令最终都调用同一个 `sync_market_table` / `backfill_market_table`，行为一致。

### 57. 指数数据接入 (`index_basic` / `index_daily`)

新增两张指数业务表与配套同步链：

- `index_basic`：多市场（`MSCI / CSI / SSE / SZSE / CICC / SW / OTH`）拉取后合并、整表覆盖刷新。`refresh-index-basic` 在 Kestra 日常任务示例中与 `refresh-trade-cal` / `refresh-stock-basic` 并列。`index_basic.list_date` 与 `exp_date` 同时入库，用于在 `index_daily` 同步前过滤指数池中处于有效期的代码。
- `index_daily`：与 `daily` / `adj_factor` 一样的字段集（OHLCV + pre_close/change/pct_chg/amount）。注册到 `MARKET_DATASETS`，自动参与 `status` / `gaps` / `check-consistency`；TimescaleDB hypertable 与 30 天压缩策略与其他市场表对齐。

`index_daily` 与现有六张市场表的关键差异：

1. 接口签名按 `ts_code` 维度（`index_daily(ts_code, trade_date)` 或 `index_daily(ts_code, start_date, end_date)`），与其余市场表的 `(trade_date)` 单参数不同。`sync_market_table` / `backfill_market_table` 在 `table_name == "index_daily"` 时分派到 `stock_sync/sync/index_daily.py` 中的专用实现，避免在 `MarketDataset` 上引入更多模式标志位。
2. 指数池来自配置项 `STOCK_SYNC_INDEX_DAILY_CODES`（逗号分隔），并按 `index_basic.list_date <= end_date` 与 `exp_date IS NULL OR exp_date >= start_date` 进一步过滤，避免对未上市或已退市指数无效请求。
3. 历史回填按 `ts_code + start_date/end_date` 区间一次性拉取后再按 `trade_date` 分组写入，减少回填阶段的接口请求数。
4. 一致性检查 `_fetch_api` 也走相同的代码过滤 + 逐代码拉取再合并的路径，从而保证与日常同步路径完全对齐。

### 58. 日常同步状态文档化与暂停集合

README、`docs/commands.md` 与 Kestra workflow 同步标注每张表的同步状态。`moneyflow_cnt_ths` 与 `moneyflow_ind_ths` 因为上游数据缺失，暂停纳入日常 sync / gaps / consistency 集合，但保留 CLI 同步与回填命令用于后续手工补数或恢复。`index_daily` 与 `index_basic` 纳入日常集合，与 `daily / adj_factor / daily_basic / moneyflow_ths` 一并强制重刷最近可检查开市日。

### 59. 可交易性与两融日频接口接入

新增 `stk_limit`、`suspend_d`、`stock_st`、`margin_detail` 四张日频市场表，作为价格驱动短线策略的可交易性和确认信号基础：

- `stk_limit` 保存每日涨跌停价，用于判断涨停、跌停、一字板和接近涨跌停状态。
- `suspend_d` 保存每日停复牌明细，用于构建实际可交易股票池；当天无停牌记录是合法空结果，因此允许空表成功。
- `stock_st` 保存每日 ST / 风险警示状态，用于避免用当前 `stock_basic.name` 回看历史造成未来函数；当天接口无返回是合法空结果，因此允许空表成功。
- `margin_detail` 保存融资融券交易明细，用于计算融资余额变化、融资买入/成交额等确认指标。

四张表都注册到 `MARKET_DATASETS`，自动参与 `status`、`gaps`、`backfill-all` 和 `check-consistency`。后续已纳入 Kestra 日常流程示例，按最近可检查开市日强制重刷。

表级起始日按真实接口探测设置：`stk_limit=2009-12-31`、`stock_st=2024-07-01`、`margin_detail=2011-01-04`；`suspend_d` 从默认起始日开始即可。早于各自起始日的完整性检查显示为 `n/a`。

### 60. 板块指数与板块成分接口接入

新增 `ths_index`、`ths_daily`、`ths_member`、`dc_index`、`dc_daily`、`dc_member` 六张业务表：

- `ths_index` 是同花顺板块指数基础表，按全量请求整表覆盖刷新，供 `ths_member` 选择板块代码。
- `ths_daily`、`dc_index`、`dc_daily` 都支持仅按 `trade_date` 拉取，复用通用 `MarketDataset` 单日同步、回填、状态和缺口模型。
- `ths_member` 与 `dc_member` 不使用无参数全量请求，因为真实探测显示无参数返回会命中上游行数上限。它们注册到 `MARKET_DATASETS` 以参与状态和缺口检查，但 `sync_market_table` / `backfill_market_table` 会分派到 `stock_sync/sync/sector_member.py`。
- `ths_member` 按本地 `ths_index.ts_code` 逐代码请求；接口返回字段没有 `trade_date`，客户端补入请求日期后再进入统一日期转换和质量校验。
- `dc_member` 按当日 `dc_index.ts_code` 逐代码请求，因此同步 `dc_member` 前必须先同步同一天的 `dc_index`。

`ths_member` 和 `dc_member` 设置 `consistency_check=False`，避免默认抽样一致性检查对每个样本日展开大量板块成分请求。仍可通过单日 sync / backfill 的写库测试和必要的 live contract 测试验证字段合同。

表级起始日：`ths_daily`、`ths_member` 从默认起始日开始；`dc_index`、`dc_daily`、`dc_member` 从真实探测可用日 `2026-05-20` 开始。早于各自起始日的完整性检查显示为 `n/a`。

### 61. 涨跌停明细与概念强度接口接入

新增 `limit_list_d`、`limit_list_ths`、`limit_cpt_list` 三张日频市场表，用于保存每日涨跌停/炸板明细、同花顺涨跌停池和涨停概念强度：

- `limit_list_d` 保存官方每日涨停、跌停、炸板明细；唯一键为 `(ts_code, trade_date, limit)`，其中 `limit` 区分 `U/D/Z`。
- `limit_list_ths` 不能只按 `trade_date` 请求，因为上游默认只返回 `涨停池`。客户端按 `涨停池`、`连扳池`、`冲刺涨停`、`炸板池`、`跌停池` 展开请求后合并；唯一键为 `(ts_code, trade_date, limit_type)`。
- `limit_cpt_list` 保存涨停最强概念列表；唯一键为 `(ts_code, trade_date)`。

`limit_list_ths` 的真实转发接口还有一个字段过滤陷阱：显式传 `fields` 时，`连扳池`、`冲刺涨停`、`炸板池` 在样本日返回 0 行；不传 `fields` 时返回字段完整且 5 类数据齐全。因此专用 `fetch_limit_list_ths()` 不传 `fields`，后续仍交给 `normalize_frame()` 做字段校验、裁剪和日期转换。

表级起始日按真实接口探测设置：`limit_list_d=2019-11-28`、`limit_list_ths=2023-11-01`、`limit_cpt_list=2023-11-13`。`limit_list_d` 和 `limit_cpt_list` 已纳入 Kestra 日常流程示例，按最近可检查开市日强制重刷。`limit_list_ths` 因上游数据缺失多，暂停日常同步，仅保留 CLI 手工排查；后续只有在数据完整性稳定后才考虑纳入最近 N 日强制刷新。

### 62. Kestra 覆盖全部未暂停落库接口

Kestra 日常流程示例按“默认纳入，明确暂停才排除”的口径维护：

- 参考表每日刷新：`trade_cal`、`stock_basic`、`index_basic`、`ths_index`。
- 日频落库表最近 N 个可检查开市日强制重刷：`daily`、`adj_factor`、`daily_basic`、`index_daily`、`ths_daily`、`dc_index`、`dc_daily`、`stk_limit`、`limit_list_d`、`limit_cpt_list`、`suspend_d`、`stock_st`、`margin_detail`、`moneyflow`、`moneyflow_dc`、`moneyflow_ths`、`top_list`、`top_inst`。
- 周期财务表每日刷新最近 N 个报告期：`fina_indicator`、`forecast`、`express`。
- 明确暂停日常同步：`limit_list_ths`、`moneyflow_cnt_ths`、`moneyflow_ind_ths`。
- 明确不落本地库：`ths_member`、`dc_member`，业务侧按需远程获取。

`gaps` 跟随同一张日频表清单，并限制在最近 N 个可检查开市日范围内，避免新纳入历史长区间时把尚未回填的旧缺口直接阻断日常调度。`check-consistency` 使用支持抽样一致性检查的日频表子集；`top_list`、`top_inst` 保留原始明细且允许合法重复行，不纳入抽样一致性检查。

### 63. Kestra 首次初始化 flow

新增独立的手工 flow `stock_sync_initial_load`，用于目标库首次初始化或重建后的历史装载。该 flow 不配置定时触发，避免大规模历史回填被日常调度误触发。

执行顺序：

- `init-db` 创建/迁移 schema。
- 刷新参考表：`trade_cal`、`stock_basic`、`index_basic`、`ths_index`。
- 回填全部未暂停且落库的日频表；每张表使用 `max(inputs.start_date, table_start_date)` 作为实际起点，避免在上游尚无历史数据的区间触发 `waiting_data`。
- 刷新最近 N 个报告期的 `fina_indicator`、`forecast`、`express`。
- 执行 `gaps` 和支持抽样一致性检查表的 `check-consistency`。

初始化 flow 继续排除明确暂停日常同步的 `limit_list_ths`、`moneyflow_cnt_ths`、`moneyflow_ind_ths`，以及明确不落本地库的 `ths_member`、`dc_member`。
