# 常用数据同步指令

本文整理 `stock-sync` 的常用本地数据同步、回填和检查命令。

## 启用环境

```bash
source .venv/bin/activate
```

## 初始化

首次使用或重建测试库后执行：

```bash
stock-sync init-db
stock-sync refresh-trade-cal
stock-sync refresh-stock-basic
stock-sync refresh-index-basic
stock-sync refresh-ths-index
```

首次初始化可在 Kestra 手工运行 `stock_sync_initial_load` flow。该 flow 会执行 `init-db`、刷新参考表、按区间回填已接入且未明确暂停的落库日频表、刷新最近 N 个财务报告期，然后运行 `gaps` 和 `check-consistency`。它不配置定时触发，避免误把历史回填当作日常任务重复运行。

`refresh-index-basic` 会按 `MSCI / CSI / SSE / SZSE / CICC / SW / OTH` 七个市场依次拉取 `index_basic` 并整表覆盖。`index_daily` 同步前必须有 `index_basic`，否则程序不知道指数代码是否在目标日处于上市状态。`refresh-ths-index` 会全量刷新同花顺板块指数基础表；`ths_member` 同步前必须有 `ths_index`。

## 同步最近开市日

```bash
stock-sync sync-daily --latest-open
stock-sync sync-adj-factor --latest-open
stock-sync sync-daily-basic --latest-open
stock-sync sync-index-daily --latest-open
stock-sync sync-ths-daily --latest-open
stock-sync sync-ths-member --latest-open
stock-sync sync-dc-index --latest-open
stock-sync sync-dc-daily --latest-open
stock-sync sync-dc-member --latest-open
stock-sync sync-stk-limit --latest-open
stock-sync sync-limit-list-d --latest-open
stock-sync sync-limit-list-ths --latest-open
stock-sync sync-limit-cpt-list --latest-open
stock-sync sync-suspend-d --latest-open
stock-sync sync-stock-st --latest-open
stock-sync sync-margin-detail --latest-open
stock-sync sync-moneyflow --latest-open
stock-sync sync-moneyflow-dc --latest-open
stock-sync sync-moneyflow-ths --latest-open
stock-sync sync-moneyflow-cnt-ths --latest-open
stock-sync sync-moneyflow-ind-ths --latest-open
```

Kestra 日常任务示例会先刷新 `trade_cal`、`stock_basic`、`index_basic`、`ths_index`，再把已接入且未明确暂停的落库日频表配置为强制重刷最近 10 个可检查开市日，以吸收 Tushare 对近日日数据的补字段或修订；随后刷新最近 N 个报告期的 `fina_indicator`、`forecast`、`express`，再运行 `gaps` 和 `check-consistency`。明确暂停日常同步的表为 `limit_list_ths`、`moneyflow_cnt_ths`、`moneyflow_ind_ths`，仍保留 CLI 手工排查/补数命令。`ths_member` 和 `dc_member` 不同步到本地库，业务使用时从远程接口按需获取。

## 同步指定交易日

```bash
stock-sync sync-daily --date 2024-01-02
stock-sync sync-adj-factor --date 2024-01-02
stock-sync sync-daily-basic --date 2024-01-02
stock-sync sync-index-daily --date 2024-01-02
stock-sync sync-ths-daily --date 2026-05-20
stock-sync sync-ths-member --date 2026-05-20
stock-sync sync-dc-index --date 2026-05-20
stock-sync sync-dc-daily --date 2026-05-20
stock-sync sync-dc-member --date 2026-05-20
stock-sync sync-stk-limit --date 2024-01-02
stock-sync sync-limit-list-d --date 2025-05-30
stock-sync sync-limit-list-ths --date 2025-05-30
stock-sync sync-limit-cpt-list --date 2025-05-30
stock-sync sync-suspend-d --date 2024-01-02
stock-sync sync-stock-st --date 2024-07-01
stock-sync sync-margin-detail --date 2024-01-02
stock-sync sync-moneyflow --date 2024-01-02
stock-sync sync-moneyflow-dc --date 2024-01-02
stock-sync sync-moneyflow-ths --date 2025-01-02
stock-sync sync-moneyflow-cnt-ths --date 2025-01-02
stock-sync sync-moneyflow-ind-ths --date 2025-01-02
```

## 强制重刷指定交易日

```bash
stock-sync sync-daily --date 2024-01-02 --force
stock-sync sync-adj-factor --date 2024-01-02 --force
stock-sync sync-daily-basic --date 2024-01-02 --force
stock-sync sync-index-daily --date 2024-01-02 --force
stock-sync sync-ths-daily --date 2026-05-20 --force
stock-sync sync-ths-member --date 2026-05-20 --force
stock-sync sync-dc-index --date 2026-05-20 --force
stock-sync sync-dc-daily --date 2026-05-20 --force
stock-sync sync-dc-member --date 2026-05-20 --force
stock-sync sync-stk-limit --date 2024-01-02 --force
stock-sync sync-limit-list-d --date 2025-05-30 --force
stock-sync sync-limit-list-ths --date 2025-05-30 --force
stock-sync sync-limit-cpt-list --date 2025-05-30 --force
stock-sync sync-suspend-d --date 2024-01-02 --force
stock-sync sync-stock-st --date 2024-07-01 --force
stock-sync sync-margin-detail --date 2024-01-02 --force
stock-sync sync-moneyflow --date 2024-01-02 --force
stock-sync sync-moneyflow-dc --date 2024-01-02 --force
stock-sync sync-moneyflow-ths --date 2025-01-02 --force
stock-sync sync-moneyflow-cnt-ths --date 2025-01-02 --force
stock-sync sync-moneyflow-ind-ths --date 2025-01-02 --force
```

## 历史回填

默认从 `--start` 开始，结束日期为本地 `trade_cal` 中不晚于当前日期的最近开市日。

```bash
stock-sync backfill-daily --start 2000-01-01
stock-sync backfill-adj-factor --start 2000-01-01
stock-sync backfill-daily-basic --start 2000-01-01
stock-sync backfill-index-daily --start 2000-01-01
stock-sync backfill-ths-daily --start 2000-01-01
stock-sync backfill-ths-member --start 2000-01-01
stock-sync backfill-dc-index --start 2026-05-20
stock-sync backfill-dc-daily --start 2026-05-20
stock-sync backfill-dc-member --start 2026-05-20
stock-sync backfill-stk-limit --start 2009-12-31
stock-sync backfill-limit-list-d --start 2019-11-28
stock-sync backfill-limit-list-ths --start 2023-11-01
stock-sync backfill-limit-cpt-list --start 2023-11-13
stock-sync backfill-suspend-d --start 2000-01-01
stock-sync backfill-stock-st --start 2024-07-01
stock-sync backfill-margin-detail --start 2011-01-04
stock-sync backfill-moneyflow --start 2000-01-01
stock-sync backfill-moneyflow-dc --start 2024-01-02
stock-sync backfill-moneyflow-ths --start 2024-12-19
stock-sync backfill-moneyflow-cnt-ths --start 2024-09-10
stock-sync backfill-moneyflow-ind-ths --start 2024-09-10
```

`backfill-index-daily` 会按配置指数池中每个 `ts_code` 使用 `start_date`/`end_date` 区间参数批量拉取一次，再按交易日分组写入。这样可以显著减少接口请求次数。`ths_member` 按本地 `ths_index.ts_code` 逐代码拉取，`dc_member` 按当日 `dc_index.ts_code` 逐代码拉取；它们不会使用上游无参数全量请求，避免命中返回行数截断。

## 指定区间回填

```bash
stock-sync backfill-daily --start 2024-01-01 --end 2024-12-31
stock-sync backfill-adj-factor --start 2024-01-01 --end 2024-12-31
stock-sync backfill-daily-basic --start 2024-01-01 --end 2024-12-31
stock-sync backfill-index-daily --start 2024-01-01 --end 2024-12-31
stock-sync backfill-ths-daily --start 2024-01-01 --end 2024-12-31
stock-sync backfill-ths-member --start 2024-01-01 --end 2024-12-31
stock-sync backfill-dc-index --start 2026-05-20 --end 2026-12-31
stock-sync backfill-dc-daily --start 2026-05-20 --end 2026-12-31
stock-sync backfill-dc-member --start 2026-05-20 --end 2026-12-31
stock-sync backfill-stk-limit --start 2024-01-01 --end 2024-12-31
stock-sync backfill-suspend-d --start 2024-01-01 --end 2024-12-31
stock-sync backfill-stock-st --start 2024-07-01 --end 2024-12-31
stock-sync backfill-margin-detail --start 2024-01-01 --end 2024-12-31
stock-sync backfill-moneyflow --start 2024-01-01 --end 2024-12-31
stock-sync backfill-moneyflow-dc --start 2024-01-02 --end 2024-12-31
stock-sync backfill-moneyflow-ths --start 2024-12-19 --end 2025-12-31
stock-sync backfill-moneyflow-cnt-ths --start 2024-09-10 --end 2025-12-31
stock-sync backfill-moneyflow-ind-ths --start 2024-09-10 --end 2025-12-31
```

## 强制重刷历史区间

```bash
stock-sync backfill-daily --start 2024-01-01 --end 2024-12-31 --force
stock-sync backfill-adj-factor --start 2024-01-01 --end 2024-12-31 --force
stock-sync backfill-daily-basic --start 2024-01-01 --end 2024-12-31 --force
stock-sync backfill-index-daily --start 2024-01-01 --end 2024-12-31 --force
stock-sync backfill-ths-daily --start 2024-01-01 --end 2024-12-31 --force
stock-sync backfill-ths-member --start 2024-01-01 --end 2024-12-31 --force
stock-sync backfill-dc-index --start 2026-05-20 --end 2026-12-31 --force
stock-sync backfill-dc-daily --start 2026-05-20 --end 2026-12-31 --force
stock-sync backfill-dc-member --start 2026-05-20 --end 2026-12-31 --force
stock-sync backfill-stk-limit --start 2024-01-01 --end 2024-12-31 --force
stock-sync backfill-suspend-d --start 2024-01-01 --end 2024-12-31 --force
stock-sync backfill-stock-st --start 2024-07-01 --end 2024-12-31 --force
stock-sync backfill-margin-detail --start 2024-01-01 --end 2024-12-31 --force
stock-sync backfill-moneyflow-ths --start 2024-12-19 --end 2025-12-31 --force
stock-sync backfill-moneyflow-cnt-ths --start 2024-09-10 --end 2025-12-31 --force
stock-sync backfill-moneyflow-ind-ths --start 2024-09-10 --end 2025-12-31 --force
```

## 重刷已压缩历史区间

如果目标日期所在 TimescaleDB chunk 已压缩，必须显式加 `--decompress` 才允许解压并重写。

```bash
stock-sync backfill-daily --start 2020-01-01 --end 2020-12-31 --force --decompress
stock-sync backfill-adj-factor --start 2020-01-01 --end 2020-12-31 --force --decompress
stock-sync backfill-daily-basic --start 2020-01-01 --end 2020-12-31 --force --decompress
stock-sync backfill-index-daily --start 2020-01-01 --end 2020-12-31 --force --decompress
stock-sync backfill-ths-daily --start 2020-01-01 --end 2020-12-31 --force --decompress
stock-sync backfill-ths-member --start 2020-01-01 --end 2020-12-31 --force --decompress
stock-sync backfill-dc-index --start 2026-05-20 --end 2026-12-31 --force --decompress
stock-sync backfill-dc-daily --start 2026-05-20 --end 2026-12-31 --force --decompress
stock-sync backfill-dc-member --start 2026-05-20 --end 2026-12-31 --force --decompress
stock-sync backfill-stk-limit --start 2020-01-01 --end 2020-12-31 --force --decompress
stock-sync backfill-suspend-d --start 2020-01-01 --end 2020-12-31 --force --decompress
stock-sync backfill-stock-st --start 2024-07-01 --end 2024-12-31 --force --decompress
stock-sync backfill-margin-detail --start 2020-01-01 --end 2020-12-31 --force --decompress
stock-sync backfill-moneyflow-ths --start 2024-12-19 --end 2025-12-31 --force --decompress
stock-sync backfill-moneyflow-cnt-ths --start 2024-09-10 --end 2025-12-31 --force --decompress
stock-sync backfill-moneyflow-ind-ths --start 2024-09-10 --end 2025-12-31 --force --decompress
```

## 检查同步状态

```bash
stock-sync status --date 2024-01-02
stock-sync status --start 2024-01-01 --end 2024-01-31
```

`status` 会输出所有注册日频市场表的状态，包括基础行情、指数、板块、可交易性和资金流向表；存在不完整交易日时返回非零退出码。

## 检查缺口

```bash
stock-sync gaps --table daily
stock-sync gaps --table adj_factor
stock-sync gaps --table daily_basic
stock-sync gaps --table index_daily
stock-sync gaps --table ths_daily
stock-sync gaps --table ths_member
stock-sync gaps --table dc_index
stock-sync gaps --table dc_daily
stock-sync gaps --table dc_member
stock-sync gaps --table stk_limit
stock-sync gaps --table suspend_d
stock-sync gaps --table stock_st
stock-sync gaps --table margin_detail
stock-sync gaps --table moneyflow
stock-sync gaps --table moneyflow_dc
stock-sync gaps --table moneyflow_ths
stock-sync gaps --table moneyflow_cnt_ths
stock-sync gaps --table moneyflow_ind_ths
stock-sync gaps --all-market-tables
```

`gaps` 无缺口时返回 0，有缺口时返回 1。不传 `--start` / `--end` 时，默认检查 `STOCK_SYNC_DEFAULT_START_DATE` 到可检查的最近开市日。
板块、可交易性表、涨跌停表和资金流向表从各自最早已验证有数据的日期起纳入完整性和缺口判断：`ths_daily`、`ths_member` 从默认起始日，`dc_index`、`dc_daily`、`dc_member` 从 `2026-05-20`，`stk_limit` 从 `2009-12-31`，`limit_list_d` 从 `2019-11-28`，`limit_list_ths` 从 `2023-11-01`，`limit_cpt_list` 从 `2023-11-13`，`stock_st` 从 `2024-07-01`，`margin_detail` 从 `2011-01-04`，`moneyflow_dc` 从 `2024-01-02`，`moneyflow_ths` 从 `2024-12-19`，`moneyflow_cnt_ths` 和 `moneyflow_ind_ths` 从 `2024-09-10`；早于各自日期显示为 `n/a`。`suspend_d` 允许从默认起始日同步。

可检查截止日规则：

- 如果当天是交易日且当前时间早于 16:00，截止日为上一个开市日。
- 如果当天是交易日且当前时间不早于 16:00，截止日为当天。
- 如果当天不是交易日，截止日为最近一个已开市交易日。

这个规则用于避免交易日 16:00 前因为 Tushare 当天数据延迟导致误报缺口。

## 抽样检查数据一致性

检查目标库数据与 Tushare 源数据是否一致：

```bash
stock-sync check-consistency
```

默认检查开启一致性检查的日频表。`ths_member`、`dc_member` 和龙虎榜原始明细表因需要按代码展开或存在合法重复原始行，不进入默认抽样一致性检查。不传 `--start` / `--end` 时，检查范围为 `STOCK_SYNC_DEFAULT_START_DATE` 到可检查的最近开市日，使用与 `gaps` 相同的 16:00 截止规则。

常用小样本检查：

```bash
stock-sync check-consistency --sample-size 1 --recent-random-size 0 --history-random-size 0
```

指定截止日检查：

```bash
stock-sync check-consistency --end 2026-05-20
```

指定检查表：

```bash
stock-sync check-consistency --tables daily
stock-sync check-consistency --tables daily,adj_factor,daily_basic
stock-sync check-consistency --tables index_daily
stock-sync check-consistency --tables ths_daily,dc_index,dc_daily
stock-sync check-consistency --tables moneyflow,moneyflow_dc
stock-sync check-consistency --tables moneyflow_ths,moneyflow_cnt_ths,moneyflow_ind_ths
```

调整抽样规模：

```bash
stock-sync check-consistency --sample-size 5 --recent-random-size 3 --history-random-size 5
```

`check-consistency` 会先检查目标范围内是否存在缺口，再从已完成交易日中抽样拉取 Tushare 源数据，与库内数据按主键、行数和全部字段值逐一比对。检查通过返回 0；发现缺口或任一字段不一致时返回 1。

## 使用测试配置

如果使用 `.env.test` 运行命令，在命令前加 `STOCK_SYNC_ENV_FILE=.env.test`。

```bash
STOCK_SYNC_ENV_FILE=.env.test stock-sync status --date 2024-01-02
STOCK_SYNC_ENV_FILE=.env.test stock-sync gaps --all-market-tables --start 2024-01-01 --end 2024-01-31
STOCK_SYNC_ENV_FILE=.env.test stock-sync check-consistency --end 2024-01-02 --sample-size 1 --recent-random-size 0 --history-random-size 0
```
