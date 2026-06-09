# Tushare 本地同步设计

## 1. 定位

第一阶段定位为：**单机个人研究库，可靠性按长期运行标准设计**。

这意味着项目优先解决：

- 数据是否幂等或可恢复。
- 是否能清楚知道哪些交易日同步成功、失败或等待数据。
- 是否能从失败点继续回填。
- 表结构是否稳定，字段语义是否贴近 Tushare 文档。
- 日常 cron 调度是否简单可靠。

暂不解决：

- 分布式调度。
- 多进程共享令牌桶。
- 外部告警。
- Parquet 历史归档。
- 分钟线、财务报表、指数、基金、港美股等扩展数据。

## 2. 架构

```text
cron / manual CLI
        |
        v
Typer commands
        |
        v
sync modules
        |
        +--> Tushare API
        |
        +--> validation
        |
        +--> PostgreSQL + TimescaleDB
        |
        +--> sync_task_state / sync_run
        |
        +--> JSONL rotating logs
```

核心原则：

- CLI 是执行入口。
- cron 或后续调度系统负责编排任务顺序。
- 数据库保存业务数据和同步状态。
- 日志文件保存详细过程。
- 单表同步模块不内置跨表顺序。

### 2.1 目录布局

首期目录布局：

```text
stock_sync/
  cli/
  sync/
  db/
  tushare/
  config.py
```

职责边界：

- `cli/`：Typer 命令入口、参数解析、顶层异常捕获、`sync_run` 生命周期。
- `sync/`：业务同步流程。同步模块内部持有事务边界，负责把拉取、校验、写入和状态更新组合为一个一致的任务单元。
- `db/`：数据库连接、SQL 执行、schema 初始化、状态表读写、TimescaleDB 辅助查询。
- `tushare/`：Tushare API 客户端封装。固定 sleep 和 retry 都在客户端内部完成，调用方不重复处理频控细节。
- `config.py`：模块级配置单例，统一读取 `.env` 和环境变量。

### 2.2 配置传递

配置采用模块级单例。

原则：

- 启动时加载 `.env`。
- 代码只读取环境变量解析后的配置对象。
- sync、db、tushare 模块从同一个配置单例读取配置。
- CLI 参数只覆盖本次命令需要覆盖的运行参数，例如 `--start`、`--end`、`--force`、`--decompress`。
- 访问 Tushare API 使用 `TUSHARE_API_URL` 配置的 HTTP 转发接口，默认示例为 `https://your-tushare-forwarder.example.com/api/tushare`，部署时必须替换为自己的服务地址。

## 3. 数据库

首期只使用一个 PostgreSQL schema，默认使用 `public`。

业务表：

```text
stock_basic
trade_cal
daily
adj_factor
daily_basic
```

元数据表：

```text
sync_task_state
sync_run
```

业务表字段名沿用 Tushare 原始字段名。日期字段统一转成 `DATE` 类型，不保留 `YYYYMMDD` 字符串。业务表不增加 `created_at`、`updated_at`。

### 3.0 Schema 管理

Schema 管理使用纯 SQL 文件，由 `stock-sync init-db` 执行。

不使用：

- ORM 自动建表。
- Alembic 迁移。
- pandas `to_sql` 自动推断表结构。

首期 DDL 编写流程：

```text
真实 Tushare API 验证字段 -> 固定 expected_columns -> 编写 SQL DDL -> init-db 执行
```

数值字段默认使用 `NUMERIC`，避免早期因为精度选择不当导致数据损失。后续如果确认性能瓶颈，再局部收窄为 `DOUBLE PRECISION` 或定点精度。

### 3.1 日期类型

Tushare 请求参数仍使用 `YYYYMMDD` 字符串，入库前转换为 `DATE`。

```python
df["trade_date"] = pd.to_datetime(df["trade_date"], format="%Y%m%d").dt.date
```

`trade_cal.cal_date` 和 `pretrade_date` 也转换为 `DATE`，其中 `pretrade_date` 允许为空。

## 4. 表写入策略

同步模块内部持有事务边界。CLI 只负责解析参数、创建 `sync_run`、调用同步模块和顶层异常处理，不在 CLI 层拼接数据库事务。

### 4.1 行情类表

适用表：

```text
daily
adj_factor
daily_basic
```

同步粒度：

```text
一张表 + 一个交易日 = 一个最小任务单元
```

写入策略：

```text
BEGIN;
DELETE FROM target_table WHERE trade_date = :trade_date;
INSERT INTO target_table (...);
COMMIT;
```

删除和插入必须在同一个事务内完成。只有事务提交成功后，才更新 `sync_task_state` 为 `success`。

三张行情表仍然保留唯一约束：

```sql
UNIQUE (ts_code, trade_date)
```

唯一约束用于防止单批数据内部重复、手工异常写入和未来策略变更带来的污染。

### 4.2 stock_basic

`stock_basic` 使用覆盖式全量刷新。

刷新时分别拉取：

```text
L: 上市
D: 退市
P: 暂停上市，如果接口仍支持或返回
```

合并后整表替换：

```text
BEGIN;
TRUNCATE stock_basic;
INSERT full stock_basic rows;
COMMIT;
```

覆盖刷新必须包含退市股票，否则 2000 年以来的历史行情会出现基础信息缺失。

### 4.3 trade_cal

`trade_cal` 使用指定范围整表覆盖刷新。

默认范围：

```text
1990-01-01 到 2035-12-31
```

流程：

```text
BEGIN;
TRUNCATE trade_cal;
INSERT full trade_cal rows;
COMMIT;
```

实现上按多个日期区间分段拉取后合并，再整表覆盖。原因是 Tushare 接口存在单次返回上限，直接拉 `1990-01-01` 到 `2035-12-31` 会被截断。

## 5. TimescaleDB

以下三张日频表建为 hypertable：

```text
daily
adj_factor
daily_basic
```

时间列：

```text
trade_date DATE
```

chunk interval：

```text
6 months
```

示例：

```sql
SELECT create_hypertable('daily', 'trade_date', chunk_time_interval => INTERVAL '6 months', if_not_exists => TRUE);
SELECT create_hypertable('adj_factor', 'trade_date', chunk_time_interval => INTERVAL '6 months', if_not_exists => TRUE);
SELECT create_hypertable('daily_basic', 'trade_date', chunk_time_interval => INTERVAL '6 months', if_not_exists => TRUE);
```

### 5.1 压缩

三张 hypertable 首期启用 30 天后自动压缩。

推荐策略：

```sql
ALTER TABLE daily SET (
  timescaledb.compress,
  timescaledb.compress_segmentby = 'ts_code',
  timescaledb.compress_orderby = 'trade_date DESC'
);

SELECT add_compression_policy('daily', INTERVAL '30 days');
```

`adj_factor` 和 `daily_basic` 使用同类策略。

### 5.2 重刷已压缩区间

默认不自动解压已压缩 chunk。使用 `--force` 重刷历史压缩区间时，如果目标范围包含已压缩 chunk，命令应报错并提示用户显式加 `--decompress`。

```bash
stock-sync backfill-daily --start 2020-01-01 --end 2020-12-31 --force
```

如果包含压缩 chunk：

```text
Error: target range includes compressed chunks. Use --decompress to rewrite compressed history.
```

显式允许：

```bash
stock-sync backfill-daily --start 2020-01-01 --end 2020-12-31 --force --decompress
```

`--decompress` 只负责允许解压并重写目标压缩区间。命令不会主动重新压缩 chunk，后续由 TimescaleDB 压缩策略或手工维护处理。

## 6. 同步状态

行情同步状态按 **表 + 交易日** 记录。

`sync_task_state` 建议字段：

```text
table_name
trade_date
status
row_count
attempt_count
last_run_id
started_at
finished_at
error_message
updated_at
```

唯一键：

```sql
UNIQUE (table_name, trade_date)
```

状态建议：

```text
running
success
failed
waiting_data
skipped
```

首期采用五状态模型，不使用 `pending`。缺失状态记录本身就表示未执行或未初始化。

状态含义：

- `running`：当前任务单元正在执行。
- `success`：当前任务单元已成功写入。
- `failed`：接口、校验或写库失败。
- `waiting_data`：交易日应有数据但 Tushare 暂未返回有效数据。
- `skipped`：因为已成功、非交易日或策略判断被跳过。

启动新任务时，应先按目标表把卡死的 `running` 重置为 `failed`，避免上一次进程异常退出后长期占用运行态。

`sync_run` 建议字段：

```text
id
command
mode
started_at
finished_at
status
error_message
```

`sync_run` 粒度为一次 CLI 调用一条记录。无论该 CLI 内部同步一个交易日，还是回填多个交易日，都只对应一个 `sync_run`。

数据库只保存任务摘要和最后错误，详细过程写入结构化日志文件。

## 7. 空数据处理

交易日行情接口返回空 DataFrame 不算成功。

规则：

- 正常交易日返回空：标记 `waiting_data` 或 `failed`，后续重试。
- 非交易日：不创建行情任务，直接跳过。
- 手工允许空结果的特殊任务：可标记 `empty`，但首期默认不使用。

对于 `daily`、`adj_factor`、`daily_basic`，正常开市日返回空通常意味着数据源尚未准备好、权限问题、接口异常或参数错误，不能直接标记为 `success(row_count=0)`。

## 8. 回填策略

历史行情默认回填起点：

```text
2000-01-01
```

回填按交易日循环，每天独立事务、独立状态。

失败策略：

```text
失败即停止
```

具体规则：

- 单日同步成功：继续下一交易日。
- 非交易日：跳过。
- 交易日返回空：标记 `waiting_data`，立即停止。
- 接口异常或写库异常：标记 `failed`，立即停止。
- 命令退出码为 `1`。

重跑策略：

- 默认跳过已经 `success` 的日期。
- `--force` 强制重刷。
- 涉及压缩 chunk 时，必须显式提供 `--decompress`。

## 9. 单日同步和日期解析

单日同步命令支持两种日期选择方式：

```bash
stock-sync sync-daily --date 2026-05-20
stock-sync sync-daily --latest-open
```

`--latest-open` 从本地 `trade_cal` 查找不晚于当前日期的最近开市日：

```sql
SELECT max(cal_date)
FROM trade_cal
WHERE is_open = 1
  AND cal_date <= current_date;
```

单日同步命令默认跳过已经 `success` 的日期。需要重刷时使用 `--force`。

跳过已成功日期时，只将本次 `sync_run` 标记为 `skipped`，不修改原有 `sync_task_state` 的 `success` 状态，避免破坏交易日完整性检查。

## 10. 完整性和缺口检查

由于单表同步模块不内置跨表顺序，需要提供交易日完整性检查。

建议命令：

```bash
stock-sync status --date 2026-05-20
stock-sync status --start 2026-01-01 --end 2026-05-20
stock-sync gaps --table daily
stock-sync gaps --all-market-tables
```

市场日完整性定义：

```text
daily、adj_factor、daily_basic 在同一 trade_date 上均为 success
```

可以提供视图或查询封装：

```text
market_day_status
- trade_date
- daily_status
- adj_factor_status
- daily_basic_status
- is_complete
```

## 11. 字段和数据质量校验

### 11.1 字段校验

每个接口定义 `expected_columns`。

规则：

- 缺少必需字段：任务失败。
- 多出未知字段：忽略未知字段并记录 warning。
- 入库字段顺序按 schema 固定。

示例：

```python
missing = set(expected_columns) - set(df.columns)
if missing:
    raise SchemaMismatch(f"daily missing columns: {missing}")

df = df[expected_columns]
```

字段确认必须先跑真实 Tushare API 验证，再写 DDL 和 `expected_columns`。这可以避免只根据文档或记忆建表导致字段遗漏。

### 11.2 轻量数据质量校验

行情表入库前做轻量校验：

- `trade_date` 全部等于当前任务日期。
- `ts_code` 非空。
- `ts_code + trade_date` 无重复。
- 价格字段非负。
- 成交量、成交额非负。

同步层不做自动修正、自动填补、异常价格剔除或跨表强一致清洗。同步层职责是可信复制数据源，而不是替代研究层清洗。

### 11.3 校验失败

校验失败时抛自定义异常，例如：

```text
SchemaMismatch
DataQualityError
WaitingDataError
CompressedChunkError
```

顶层 CLI 捕获自定义异常，负责：

- 写入 `sync_run` 失败摘要。
- 将当前 `sync_task_state` 标记为 `failed` 或 `waiting_data`。
- 输出结构化日志。
- 返回非零退出码。

## 12. 限速和重试

首期采用固定 sleep + retry。

默认配置：

```env
STOCK_SYNC_REQUEST_SLEEP_SECONDS=0.5
STOCK_SYNC_MAX_RETRIES=3
STOCK_SYNC_RETRY_WAIT_SECONDS=1
```

行为：

- 每次 Tushare 请求后 sleep。
- 请求失败最多重试 3 次。
- 重试后仍失败则记录 `failed`，并按当前任务策略停止。

固定 sleep 和 retry 封装在 `TushareClient` 内部。sync 模块只调用语义化方法，例如 `fetch_daily(trade_date)`，不直接处理 Tushare 频控细节。

首期不做令牌桶。后续如果出现多进程并发或共享额度需求，再引入数据库级或 Redis 级 rate limiter。

## 13. 日志

首期接入结构化日志和文件轮转。

日志库使用 Python 标准库 `logging`，不引入额外日志框架。

输出：

- 控制台：简洁文本，方便手工运行。
- 文件：JSON Lines，方便 grep、分析和后续接监控。

文件轮转：

- 按天轮转。
- 默认保留 30 天。
- 日志目录由 `STOCK_SYNC_LOG_DIR` 配置。

日志字段至少包含：

```text
timestamp
level
event
table_name
trade_date
run_id
status
row_count
attempt
elapsed_ms
error_message
```

示例：

```json
{"level":"INFO","event":"write_success","table_name":"daily","trade_date":"2026-05-20","row_count":5321,"elapsed_ms":842}
```

## 14. 告警

首期不接外部告警。

失败暴露方式：

- CLI 退出码。
- 控制台日志。
- JSONL 文件日志。
- `status` / `gaps` 命令。
- `sync_task_state` / `sync_run` 查询。

后续可预留：

```env
STOCK_SYNC_ALERT_WEBHOOK_URL=
```

## 15. 测试策略

测试使用真实 Tushare token + 真实 PostgreSQL/TimescaleDB，由 `.env.test` 驱动。

原因：

- 当前项目的主要风险在 API 字段、数据库类型、TimescaleDB 行为和事务边界。
- 这些风险用纯 mock 覆盖价值有限。
- 字段确认本身也要求先跑真实 API。

测试要求：

- 测试读取 `.env.test` 中的 `TUSHARE_TOKEN` 和 `DATABASE_URL`，pytest 默认通过 `STOCK_SYNC_ENV_FILE=.env.test` 加载。
- 测试库应使用独立数据库或独立 schema，避免污染目标研究库。
- 测试前可执行 `init-db`。
- 核心测试覆盖 Tushare HTTP contract、`init-db`、`refresh-stock-basic`、单日 `daily` / `adj_factor` / `daily_basic` 同步、非交易日跳过和重复运行跳过。
