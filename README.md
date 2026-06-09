# stock-sync-tushare

`stock-sync-tushare` 是一个把 Tushare A 股日频数据同步到本地 PostgreSQL + TimescaleDB 的个人研究库工具。

项目目标不是封装 Tushare 的全部接口，而是构建一个可长期运行、可恢复、可检查缺口的日频数据基座。Python 包和 CLI 命令仍叫 `stock-sync`。

## 功能

- 同步 A 股日频行情、复权因子、每日指标、指数、板块、涨跌停、停复牌、融资融券、资金流向、龙虎榜和部分财务数据。
- 支持单日同步、历史回填、最近开市日增量、强制重刷和压缩分区解压重写。
- 用 `sync_task_state` 记录每张表、每个交易日的同步状态，支持失败后继续回填。
- 提供 `status`、`gaps`、`check-consistency` 做完整性和源库抽样一致性检查。
- 表结构尽量贴近 Tushare 原始字段，方便对照官方文档和后续研究使用。

## 架构

```text
CLI / scheduler
    |
    v
stock_sync.cli
    |
    v
stock_sync.sync
    |
    +--> Tushare HTTP forwarder
    +--> validation
    +--> PostgreSQL + TimescaleDB
    +--> sync_task_state / sync_run
    +--> JSONL rotating logs
```

主要目录：

```text
stock_sync/
  cli/       Typer 命令入口
  sync/      同步流程和业务事务边界
  db/        schema、连接、写入、状态和 TimescaleDB 辅助逻辑
  tushare/   Tushare HTTP 客户端、字段定义、重试和限速
  config.py  环境变量配置
docs/        设计、命令和决策记录
ops/kestra/  Kestra flow 示例
tests/       集成测试
```

## 数据范围

业务表直接使用 Tushare 接口名：

| 表名 | 用途 | 写入策略 | 状态 |
|---|---|---|---|
| `stock_basic` | 股票基础信息 | 多状态拉取后整表覆盖 | 日常同步 |
| `trade_cal` | 交易日历 | 日期范围整表覆盖 | 日常同步 |
| `daily` | A 股日线行情 | 按交易日先删后插 | 日常同步 |
| `adj_factor` | 复权因子 | 按交易日先删后插 | 日常同步 |
| `daily_basic` | 每日估值、市值、换手率等 | 按交易日先删后插 | 日常同步 |
| `index_basic` | 指数基础信息 | 多市场拉取后整表覆盖 | 日常同步 |
| `index_daily` | 指数日线行情 | 按交易日先删后插 | 日常同步 |
| `ths_index` | 同花顺板块指数基础信息 | 整表覆盖 | 日常同步 |
| `ths_daily` | 同花顺板块指数行情 | 按交易日先删后插 | 日常同步 |
| `dc_index` | 东方财富板块指数快照 | 按交易日先删后插 | 日常同步 |
| `dc_daily` | 东方财富板块指数行情 | 按交易日先删后插 | 日常同步 |
| `stk_limit` | 每日涨跌停价 | 按交易日先删后插 | 日常同步 |
| `limit_list_d` | 每日涨停、跌停、炸板明细 | 按交易日先删后插 | 日常同步 |
| `limit_cpt_list` | 涨停最强概念列表 | 按交易日先删后插 | 日常同步 |
| `suspend_d` | 每日停复牌明细 | 按交易日先删后插 | 日常同步 |
| `stock_st` | ST / 风险警示股票 | 按交易日先删后插 | 日常同步 |
| `margin_detail` | 融资融券交易明细 | 按交易日先删后插 | 日常同步 |
| `moneyflow` | 个股资金流向 | 按交易日先删后插 | 日常同步 |
| `moneyflow_dc` | 东方财富个股资金流向 | 按交易日先删后插 | 日常同步 |
| `moneyflow_ths` | 同花顺个股资金流向 | 按交易日先删后插 | 日常同步 |
| `top_list` | 龙虎榜每日明细 | 按交易日先删后插 | 日常同步 |
| `top_inst` | 龙虎榜机构成交明细 | 按交易日先删后插 | 日常同步 |
| `fina_indicator` | 财务指标 | 按报告期先删后插 | 最近 N 期同步 |
| `forecast` | 业绩预告 | 按报告期先删后插 | 最近 N 期同步 |
| `express` | 业绩快报 | 按报告期先删后插 | 最近 N 期同步 |

`ths_member` 和 `dc_member` 不落本地库，业务使用时从远程接口按需获取。`limit_list_ths`、`moneyflow_cnt_ths`、`moneyflow_ind_ths` 保留 CLI 手工排查或补数命令，默认不放入日常同步任务。

元数据表：

| 表名 | 用途 |
|---|---|
| `sync_task_state` | 记录每张表、每个交易日的同步状态 |
| `sync_run` | 记录每次 CLI 命令运行概要 |

## 前置条件

- Python 3.11+
- PostgreSQL
- TimescaleDB extension
- Tushare token
- 一个兼容本项目请求格式的 Tushare HTTP 转发服务

项目不会提交任何真实 `.env` 文件。请只把自己的 token、数据库连接串和转发服务地址放在本地环境文件或部署环境变量里。

## 安装

```bash
uv venv --python 3.11 .venv
source .venv/bin/activate
uv pip install -e '.[dev]'
```

如果不用 `uv`，也可以在 Python 3.11+ 虚拟环境中安装：

```bash
python -m pip install -e '.[dev]'
```

## 配置

复制示例配置：

```bash
cp .env.example .env
```

至少填写：

```env
TUSHARE_TOKEN=your-token
TUSHARE_API_URL=https://your-tushare-forwarder.example.com/api/tushare
DATABASE_URL=postgresql+psycopg://user:pass@localhost:5432/stock_sync
```

`TUSHARE_API_URL` 是 HTTP 转发服务地址。`TushareClient` 会向该地址发送：

```json
{
  "api_name": "daily",
  "token": "your-token",
  "params": {"trade_date": "20240102"},
  "fields": "ts_code,trade_date,open,high,low,close"
}
```

如果 `TUSHARE_API_URL` 指向根路径，例如 `https://example.com/tushare`，客户端会按 path-style 访问 `https://example.com/tushare/{api_name}`；如果地址已经以 `/api/tushare` 结尾，则保持原地址不拼接接口名。

完整配置项见 [.env.example](.env.example)。

## 初始化

先创建数据库，并确保启用 TimescaleDB extension。随后执行：

```bash
stock-sync init-db
stock-sync refresh-trade-cal
stock-sync refresh-stock-basic
stock-sync refresh-index-basic
stock-sync refresh-ths-index
```

`init-db` 执行 [stock_sync/db/schema.sql](stock_sync/db/schema.sql)，不使用 ORM 自动建表或 Alembic 迁移。

## 常用命令

同步一个交易日：

```bash
stock-sync sync-daily --date 2024-01-02
stock-sync sync-adj-factor --date 2024-01-02
stock-sync sync-daily-basic --date 2024-01-02
stock-sync sync-index-daily --date 2024-01-02
```

同步最近开市日：

```bash
stock-sync sync-daily --latest-open
stock-sync sync-adj-factor --latest-open
stock-sync sync-daily-basic --latest-open
stock-sync sync-index-daily --latest-open
```

历史回填：

```bash
stock-sync backfill-daily --start 2000-01-01
stock-sync backfill-adj-factor --start 2000-01-01
stock-sync backfill-daily-basic --start 2000-01-01
stock-sync backfill-index-daily --start 2000-01-01
```

状态和缺口检查：

```bash
stock-sync status --date 2024-01-02
stock-sync status --start 2024-01-01 --end 2024-01-31
stock-sync gaps --all-market-tables
stock-sync check-consistency --end 2024-01-02 --sample-size 1
```

完整命令清单见 [docs/commands.md](docs/commands.md)。

## 测试

测试套件以集成测试为主，会访问真实 Tushare 转发服务和 PostgreSQL/TimescaleDB 测试库。先准备测试配置：

```bash
cp .env.test.example .env.test
```

填写 `.env.test` 后运行：

```bash
STOCK_SYNC_ENV_FILE=.env.test python -m pytest
```

测试库保护规则：pytest 会拒绝数据库名不包含 `test`、`dev` 或 `local` 的 `DATABASE_URL`，降低误连真实研究库的风险。

## 调度

仓库提供两个 Kestra flow 示例：

- [ops/kestra/stock_sync_initial_load.yml](ops/kestra/stock_sync_initial_load.yml)：首次初始化和历史回填。
- [ops/kestra/stock_sync_daily.yml](ops/kestra/stock_sync_daily.yml)：日常同步、缺口检查和一致性检查。

这些 flow 中的路径、镜像和运行方式是部署示例，需要按自己的服务器目录、容器镜像和环境变量管理方式调整。

## 安全

- 不要提交 `.env`、`.env.test`、日志、数据库目录或任何真实 token。
- `.gitignore` 已忽略 `.env.*`，只允许提交 `.env.example` 和 `.env.test.example`。
- 如果曾经把真实 token 或数据库连接串提交到 Git 历史，清理历史不等于撤销泄露，应立即轮换凭据。
- `stock-sync config` 只输出 token 是否已配置，不输出 token 和 `DATABASE_URL` 原文。

## 文档

- [docs/design.md](docs/design.md)：架构和同步策略。
- [docs/decisions.md](docs/decisions.md)：主要设计决策记录。
- [docs/commands.md](docs/commands.md)：完整 CLI 命令清单。

## 官方参考

- [Tushare stock_basic](https://tushare.pro/document/2?doc_id=25)
- [Tushare trade_cal](https://tushare.pro/document/2?doc_id=26)
- [Tushare daily](https://tushare.pro/document/2?doc_id=27)
- [Tushare adj_factor](https://tushare.pro/document/2?doc_id=28)
- [Tushare daily_basic](https://tushare.pro/document/2?doc_id=32)
- [Tushare index_basic](https://tushare.pro/document/2?doc_id=94)
- [Tushare index_daily](https://tushare.pro/document/2?doc_id=95)
- [Tushare limit_list_d](https://tushare.pro/document/2?doc_id=298)
- [Tushare limit_list_ths](https://tushare.pro/document/2?doc_id=355)
- [Tushare limit_cpt_list](https://tushare.pro/document/2?doc_id=357)
- [Tushare moneyflow_ths](https://tushare.pro/document/2?doc_id=348)
- [Tushare moneyflow_cnt_ths](https://tushare.pro/document/2?doc_id=371)
- [Tushare moneyflow_ind_ths](https://tushare.pro/document/2?doc_id=343)
- [Tushare 权限与更新说明](https://tushare.pro/document/1?doc_id=108)
