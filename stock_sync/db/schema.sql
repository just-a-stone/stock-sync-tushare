CREATE EXTENSION IF NOT EXISTS timescaledb;

CREATE TABLE IF NOT EXISTS stock_basic (
    ts_code TEXT PRIMARY KEY,
    symbol TEXT,
    name TEXT,
    area TEXT,
    industry TEXT,
    fullname TEXT,
    enname TEXT,
    cnspell TEXT,
    market TEXT,
    exchange TEXT,
    curr_type TEXT,
    list_status TEXT NOT NULL,
    list_date DATE,
    delist_date DATE,
    is_hs TEXT,
    act_name TEXT,
    act_ent_type TEXT
);

CREATE TABLE IF NOT EXISTS trade_cal (
    exchange TEXT NOT NULL,
    cal_date DATE NOT NULL,
    is_open INTEGER NOT NULL,
    pretrade_date DATE,
    PRIMARY KEY (exchange, cal_date)
);

CREATE TABLE IF NOT EXISTS daily (
    ts_code TEXT NOT NULL,
    trade_date DATE NOT NULL,
    open NUMERIC,
    high NUMERIC,
    low NUMERIC,
    close NUMERIC,
    pre_close NUMERIC,
    change NUMERIC,
    pct_chg NUMERIC,
    vol NUMERIC,
    amount NUMERIC,
    UNIQUE (ts_code, trade_date)
);

CREATE TABLE IF NOT EXISTS adj_factor (
    ts_code TEXT NOT NULL,
    trade_date DATE NOT NULL,
    adj_factor NUMERIC,
    UNIQUE (ts_code, trade_date)
);

CREATE TABLE IF NOT EXISTS daily_basic (
    ts_code TEXT NOT NULL,
    trade_date DATE NOT NULL,
    close NUMERIC,
    turnover_rate NUMERIC,
    turnover_rate_f NUMERIC,
    volume_ratio NUMERIC,
    pe NUMERIC,
    pe_ttm NUMERIC,
    pb NUMERIC,
    ps NUMERIC,
    ps_ttm NUMERIC,
    dv_ratio NUMERIC,
    dv_ttm NUMERIC,
    total_share NUMERIC,
    float_share NUMERIC,
    free_share NUMERIC,
    total_mv NUMERIC,
    circ_mv NUMERIC,
    UNIQUE (ts_code, trade_date)
);

CREATE TABLE IF NOT EXISTS stk_limit (
    trade_date DATE NOT NULL,
    ts_code TEXT NOT NULL,
    pre_close NUMERIC,
    up_limit NUMERIC,
    down_limit NUMERIC,
    UNIQUE (ts_code, trade_date)
);

CREATE TABLE IF NOT EXISTS limit_list_d (
    trade_date DATE NOT NULL,
    ts_code TEXT NOT NULL,
    industry TEXT,
    name TEXT,
    close NUMERIC,
    pct_chg NUMERIC,
    amount NUMERIC,
    limit_amount NUMERIC,
    float_mv NUMERIC,
    total_mv NUMERIC,
    turnover_ratio NUMERIC,
    fd_amount NUMERIC,
    first_time TEXT,
    last_time TEXT,
    open_times NUMERIC,
    up_stat TEXT,
    limit_times NUMERIC,
    "limit" TEXT NOT NULL,
    UNIQUE (ts_code, trade_date, "limit")
);

CREATE TABLE IF NOT EXISTS limit_list_ths (
    trade_date DATE NOT NULL,
    ts_code TEXT NOT NULL,
    name TEXT,
    price NUMERIC,
    pct_chg NUMERIC,
    open_num NUMERIC,
    lu_desc TEXT,
    limit_type TEXT NOT NULL,
    tag TEXT,
    status TEXT,
    limit_order NUMERIC,
    limit_amount NUMERIC,
    turnover_rate NUMERIC,
    free_float NUMERIC,
    lu_limit_order NUMERIC,
    limit_up_suc_rate NUMERIC,
    turnover NUMERIC,
    market_type TEXT,
    UNIQUE (ts_code, trade_date, limit_type)
);

CREATE TABLE IF NOT EXISTS limit_cpt_list (
    ts_code TEXT NOT NULL,
    name TEXT,
    trade_date DATE NOT NULL,
    days NUMERIC,
    up_stat TEXT,
    cons_nums NUMERIC,
    up_nums NUMERIC,
    pct_chg NUMERIC,
    rank NUMERIC,
    UNIQUE (ts_code, trade_date)
);

CREATE TABLE IF NOT EXISTS suspend_d (
    ts_code TEXT NOT NULL,
    trade_date DATE NOT NULL,
    suspend_timing TEXT,
    suspend_type TEXT,
    UNIQUE (ts_code, trade_date, suspend_type)
);

CREATE TABLE IF NOT EXISTS stock_st (
    ts_code TEXT NOT NULL,
    name TEXT,
    trade_date DATE NOT NULL,
    type TEXT NOT NULL,
    type_name TEXT,
    UNIQUE (ts_code, trade_date, type)
);

CREATE TABLE IF NOT EXISTS margin_detail (
    trade_date DATE NOT NULL,
    ts_code TEXT NOT NULL,
    rzye NUMERIC,
    rqye NUMERIC,
    rzmre NUMERIC,
    rqyl NUMERIC,
    rzche NUMERIC,
    rqchl NUMERIC,
    rqmcl NUMERIC,
    rzrqye NUMERIC,
    UNIQUE (ts_code, trade_date)
);

CREATE TABLE IF NOT EXISTS ths_index (
    ts_code TEXT PRIMARY KEY,
    name TEXT,
    count NUMERIC,
    exchange TEXT,
    list_date DATE,
    type TEXT
);

CREATE TABLE IF NOT EXISTS ths_daily (
    ts_code TEXT NOT NULL,
    trade_date DATE NOT NULL,
    open NUMERIC,
    high NUMERIC,
    low NUMERIC,
    close NUMERIC,
    pre_close NUMERIC,
    avg_price NUMERIC,
    change NUMERIC,
    pct_change NUMERIC,
    vol NUMERIC,
    turnover_rate NUMERIC,
    UNIQUE (ts_code, trade_date)
);

CREATE TABLE IF NOT EXISTS dc_index (
    ts_code TEXT NOT NULL,
    trade_date DATE NOT NULL,
    name TEXT,
    "leading" TEXT,
    leading_code TEXT,
    pct_change NUMERIC,
    leading_pct NUMERIC,
    total_mv NUMERIC,
    turnover_rate NUMERIC,
    up_num INTEGER,
    down_num INTEGER,
    idx_type TEXT,
    level TEXT,
    UNIQUE (ts_code, trade_date)
);

CREATE TABLE IF NOT EXISTS dc_daily (
    ts_code TEXT NOT NULL,
    trade_date DATE NOT NULL,
    close NUMERIC,
    open NUMERIC,
    high NUMERIC,
    low NUMERIC,
    change NUMERIC,
    pct_change NUMERIC,
    vol NUMERIC,
    amount NUMERIC,
    swing NUMERIC,
    turnover_rate NUMERIC,
    category TEXT,
    UNIQUE (ts_code, trade_date)
);

CREATE TABLE IF NOT EXISTS ths_member (
    trade_date DATE NOT NULL,
    ts_code TEXT NOT NULL,
    con_code TEXT NOT NULL,
    con_name TEXT,
    UNIQUE (trade_date, ts_code, con_code)
);

CREATE TABLE IF NOT EXISTS dc_member (
    trade_date DATE NOT NULL,
    ts_code TEXT NOT NULL,
    con_code TEXT NOT NULL,
    name TEXT,
    UNIQUE (trade_date, ts_code, con_code)
);

CREATE TABLE IF NOT EXISTS moneyflow (
    ts_code TEXT NOT NULL,
    trade_date DATE NOT NULL,
    buy_sm_vol NUMERIC,
    buy_sm_amount NUMERIC,
    sell_sm_vol NUMERIC,
    sell_sm_amount NUMERIC,
    buy_md_vol NUMERIC,
    buy_md_amount NUMERIC,
    sell_md_vol NUMERIC,
    sell_md_amount NUMERIC,
    buy_lg_vol NUMERIC,
    buy_lg_amount NUMERIC,
    sell_lg_vol NUMERIC,
    sell_lg_amount NUMERIC,
    buy_elg_vol NUMERIC,
    buy_elg_amount NUMERIC,
    sell_elg_vol NUMERIC,
    sell_elg_amount NUMERIC,
    net_mf_vol NUMERIC,
    net_mf_amount NUMERIC,
    UNIQUE (ts_code, trade_date)
);

CREATE TABLE IF NOT EXISTS moneyflow_dc (
    trade_date DATE NOT NULL,
    ts_code TEXT NOT NULL,
    name TEXT,
    pct_change NUMERIC,
    close NUMERIC,
    net_amount NUMERIC,
    net_amount_rate NUMERIC,
    buy_elg_amount NUMERIC,
    buy_elg_amount_rate NUMERIC,
    buy_lg_amount NUMERIC,
    buy_lg_amount_rate NUMERIC,
    buy_md_amount NUMERIC,
    buy_md_amount_rate NUMERIC,
    buy_sm_amount NUMERIC,
    buy_sm_amount_rate NUMERIC,
    UNIQUE (ts_code, trade_date)
);

CREATE TABLE IF NOT EXISTS moneyflow_ths (
    trade_date DATE NOT NULL,
    ts_code TEXT NOT NULL,
    name TEXT,
    pct_change NUMERIC,
    latest NUMERIC,
    net_amount NUMERIC,
    net_d5_amount NUMERIC,
    buy_lg_amount NUMERIC,
    buy_lg_amount_rate NUMERIC,
    buy_md_amount NUMERIC,
    buy_md_amount_rate NUMERIC,
    buy_sm_amount NUMERIC,
    buy_sm_amount_rate NUMERIC,
    UNIQUE (ts_code, trade_date)
);

CREATE TABLE IF NOT EXISTS moneyflow_cnt_ths (
    trade_date DATE NOT NULL,
    ts_code TEXT NOT NULL,
    name TEXT,
    lead_stock TEXT,
    close_price NUMERIC,
    pct_change NUMERIC,
    industry_index NUMERIC,
    company_num NUMERIC,
    pct_change_stock NUMERIC,
    net_buy_amount NUMERIC,
    net_sell_amount NUMERIC,
    net_amount NUMERIC,
    UNIQUE (ts_code, trade_date)
);

CREATE TABLE IF NOT EXISTS moneyflow_ind_ths (
    trade_date DATE NOT NULL,
    ts_code TEXT NOT NULL,
    industry TEXT,
    lead_stock TEXT,
    close NUMERIC,
    pct_change NUMERIC,
    company_num NUMERIC,
    pct_change_stock NUMERIC,
    close_price NUMERIC,
    net_buy_amount NUMERIC,
    net_sell_amount NUMERIC,
    net_amount NUMERIC,
    UNIQUE (ts_code, trade_date)
);

CREATE TABLE IF NOT EXISTS index_basic (
    ts_code TEXT PRIMARY KEY,
    name TEXT,
    fullname TEXT,
    market TEXT,
    publisher TEXT,
    index_type TEXT,
    category TEXT,
    base_date DATE,
    base_point NUMERIC,
    list_date DATE,
    weight_rule TEXT,
    "desc" TEXT,
    exp_date DATE
);

CREATE TABLE IF NOT EXISTS index_daily (
    ts_code TEXT NOT NULL,
    trade_date DATE NOT NULL,
    open NUMERIC,
    high NUMERIC,
    low NUMERIC,
    close NUMERIC,
    pre_close NUMERIC,
    change NUMERIC,
    pct_chg NUMERIC,
    vol NUMERIC,
    amount NUMERIC,
    UNIQUE (ts_code, trade_date)
);

CREATE TABLE IF NOT EXISTS top_list (
    trade_date DATE NOT NULL,
    ts_code TEXT NOT NULL,
    name TEXT,
    close NUMERIC,
    pct_change NUMERIC,
    turnover_rate NUMERIC,
    amount NUMERIC,
    l_sell NUMERIC,
    l_buy NUMERIC,
    l_amount NUMERIC,
    net_amount NUMERIC,
    net_rate NUMERIC,
    amount_rate NUMERIC,
    float_values NUMERIC,
    reason TEXT
);

CREATE TABLE IF NOT EXISTS top_inst (
    trade_date DATE NOT NULL,
    ts_code TEXT NOT NULL,
    exalter TEXT,
    side TEXT,
    buy NUMERIC,
    buy_rate NUMERIC,
    sell NUMERIC,
    sell_rate NUMERIC,
    net_buy NUMERIC,
    reason TEXT
);

CREATE TABLE IF NOT EXISTS fina_indicator (
    ts_code TEXT NOT NULL,
    ann_date DATE NOT NULL,
    end_date DATE NOT NULL,
    eps NUMERIC,
    dt_eps NUMERIC,
    total_revenue_ps NUMERIC,
    revenue_ps NUMERIC,
    capital_rese_ps NUMERIC,
    surplus_rese_ps NUMERIC,
    undist_profit_ps NUMERIC,
    diluted2_eps NUMERIC,
    bps NUMERIC,
    ocfps NUMERIC,
    retainedps NUMERIC,
    cfps NUMERIC,
    ebit_ps NUMERIC,
    fcff_ps NUMERIC,
    fcfe_ps NUMERIC,
    extra_item NUMERIC,
    profit_dedt NUMERIC,
    gross_margin NUMERIC,
    netprofit_margin NUMERIC,
    grossprofit_margin NUMERIC,
    cogs_of_sales NUMERIC,
    expense_of_sales NUMERIC,
    profit_to_gr NUMERIC,
    saleexp_to_gr NUMERIC,
    adminexp_of_gr NUMERIC,
    finaexp_of_gr NUMERIC,
    impai_ttm NUMERIC,
    gc_of_gr NUMERIC,
    op_of_gr NUMERIC,
    ebit_of_gr NUMERIC,
    profit_to_op NUMERIC,
    current_ratio NUMERIC,
    quick_ratio NUMERIC,
    cash_ratio NUMERIC,
    debt_to_assets NUMERIC,
    assets_to_eqt NUMERIC,
    dp_assets_to_eqt NUMERIC,
    ca_to_assets NUMERIC,
    nca_to_assets NUMERIC,
    tbassets_to_totalassets NUMERIC,
    int_to_talcap NUMERIC,
    eqt_to_talcapital NUMERIC,
    currentdebt_to_debt NUMERIC,
    longdeb_to_debt NUMERIC,
    ocf_to_shortdebt NUMERIC,
    debt_to_eqt NUMERIC,
    eqt_to_debt NUMERIC,
    eqt_to_interestdebt NUMERIC,
    tangibleasset_to_debt NUMERIC,
    tangasset_to_intdebt NUMERIC,
    tangibleasset_to_netdebt NUMERIC,
    ocf_to_debt NUMERIC,
    ar_turn NUMERIC,
    ca_turn NUMERIC,
    fa_turn NUMERIC,
    assets_turn NUMERIC,
    turn_days NUMERIC,
    roe NUMERIC,
    roe_waa NUMERIC,
    roe_dt NUMERIC,
    roa NUMERIC,
    npta NUMERIC,
    roic NUMERIC,
    roe_yearly NUMERIC,
    roa2_yearly NUMERIC,
    roa_yearly NUMERIC,
    roa_dp NUMERIC,
    op_income NUMERIC,
    ebit NUMERIC,
    ebitda NUMERIC,
    fcff NUMERIC,
    fcfe NUMERIC,
    current_exint NUMERIC,
    noncurrent_exint NUMERIC,
    interestdebt NUMERIC,
    netdebt NUMERIC,
    tangible_asset NUMERIC,
    working_capital NUMERIC,
    networking_capital NUMERIC,
    invest_capital NUMERIC,
    retained_earnings NUMERIC,
    fixed_assets NUMERIC,
    q_saleexp_to_gr NUMERIC,
    q_gc_to_gr NUMERIC,
    q_roe NUMERIC,
    q_dt_roe NUMERIC,
    q_npta NUMERIC,
    q_ocf_to_sales NUMERIC,
    basic_eps_yoy NUMERIC,
    dt_eps_yoy NUMERIC,
    cfps_yoy NUMERIC,
    op_yoy NUMERIC,
    ebt_yoy NUMERIC,
    netprofit_yoy NUMERIC,
    dt_netprofit_yoy NUMERIC,
    ocf_yoy NUMERIC,
    roe_yoy NUMERIC,
    bps_yoy NUMERIC,
    assets_yoy NUMERIC,
    eqt_yoy NUMERIC,
    tr_yoy NUMERIC,
    or_yoy NUMERIC,
    q_sales_yoy NUMERIC,
    q_op_qoq NUMERIC,
    equity_yoy NUMERIC,
    update_flag TEXT NOT NULL DEFAULT '0',
    UNIQUE (ts_code, end_date, ann_date, update_flag)
);

CREATE TABLE IF NOT EXISTS forecast (
    ts_code TEXT NOT NULL,
    ann_date DATE NOT NULL,
    end_date DATE NOT NULL,
    type TEXT,
    p_change_min NUMERIC,
    p_change_max NUMERIC,
    net_profit_min NUMERIC,
    net_profit_max NUMERIC,
    last_parent_net NUMERIC,
    first_ann_date DATE,
    summary TEXT,
    change_reason TEXT
);

CREATE TABLE IF NOT EXISTS express (
    ts_code TEXT NOT NULL,
    ann_date DATE NOT NULL,
    end_date DATE NOT NULL,
    revenue NUMERIC,
    operate_profit NUMERIC,
    total_profit NUMERIC,
    n_income NUMERIC,
    total_assets NUMERIC,
    total_hldr_eqy_exc_min_int NUMERIC,
    diluted_eps NUMERIC,
    diluted_roe NUMERIC,
    yoy_net_profit NUMERIC,
    bps NUMERIC,
    yoy_sales NUMERIC,
    yoy_op NUMERIC,
    yoy_tp NUMERIC,
    yoy_dedu_np NUMERIC,
    yoy_eps NUMERIC,
    yoy_roe NUMERIC,
    growth_assets NUMERIC,
    yoy_equity NUMERIC,
    growth_bps NUMERIC,
    or_last_year NUMERIC,
    op_last_year NUMERIC,
    tp_last_year NUMERIC,
    np_last_year NUMERIC,
    eps_last_year NUMERIC,
    open_net_assets NUMERIC,
    open_bps NUMERIC,
    perf_summary TEXT,
    is_audit INTEGER,
    remark TEXT,
    UNIQUE (ts_code, end_date, ann_date)
);

CREATE TABLE IF NOT EXISTS sync_run (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    command TEXT NOT NULL,
    mode TEXT,
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at TIMESTAMPTZ,
    status VARCHAR(20) NOT NULL,
    error_message TEXT,
    CHECK (status IN ({STATUS_VALUES}))
);

CREATE TABLE IF NOT EXISTS sync_task_state (
    table_name TEXT NOT NULL,
    trade_date DATE NOT NULL,
    status VARCHAR(20) NOT NULL,
    row_count INTEGER,
    attempt_count INTEGER NOT NULL DEFAULT 0,
    last_run_id BIGINT REFERENCES sync_run(id),
    started_at TIMESTAMPTZ,
    finished_at TIMESTAMPTZ,
    error_message TEXT,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (table_name, trade_date),
    CHECK (status IN ({STATUS_VALUES}))
);

CREATE INDEX IF NOT EXISTS idx_daily_trade_date ON daily (trade_date);
CREATE INDEX IF NOT EXISTS idx_daily_ts_code_trade_date ON daily (ts_code, trade_date DESC);
CREATE INDEX IF NOT EXISTS idx_adj_factor_trade_date ON adj_factor (trade_date);
CREATE INDEX IF NOT EXISTS idx_adj_factor_ts_code_trade_date ON adj_factor (ts_code, trade_date DESC);
CREATE INDEX IF NOT EXISTS idx_daily_basic_trade_date ON daily_basic (trade_date);
CREATE INDEX IF NOT EXISTS idx_daily_basic_ts_code_trade_date ON daily_basic (ts_code, trade_date DESC);
CREATE INDEX IF NOT EXISTS idx_stk_limit_trade_date ON stk_limit (trade_date);
CREATE INDEX IF NOT EXISTS idx_stk_limit_ts_code_trade_date ON stk_limit (ts_code, trade_date DESC);
CREATE INDEX IF NOT EXISTS idx_limit_list_d_trade_date ON limit_list_d (trade_date);
CREATE INDEX IF NOT EXISTS idx_limit_list_d_ts_code_trade_date ON limit_list_d (ts_code, trade_date DESC);
CREATE INDEX IF NOT EXISTS idx_limit_list_ths_trade_date ON limit_list_ths (trade_date);
CREATE INDEX IF NOT EXISTS idx_limit_list_ths_ts_code_trade_date ON limit_list_ths (ts_code, trade_date DESC);
CREATE INDEX IF NOT EXISTS idx_limit_cpt_list_trade_date ON limit_cpt_list (trade_date);
CREATE INDEX IF NOT EXISTS idx_limit_cpt_list_ts_code_trade_date ON limit_cpt_list (ts_code, trade_date DESC);
CREATE INDEX IF NOT EXISTS idx_suspend_d_trade_date ON suspend_d (trade_date);
CREATE INDEX IF NOT EXISTS idx_suspend_d_ts_code_trade_date ON suspend_d (ts_code, trade_date DESC);
CREATE INDEX IF NOT EXISTS idx_stock_st_trade_date ON stock_st (trade_date);
CREATE INDEX IF NOT EXISTS idx_stock_st_ts_code_trade_date ON stock_st (ts_code, trade_date DESC);
CREATE INDEX IF NOT EXISTS idx_margin_detail_trade_date ON margin_detail (trade_date);
CREATE INDEX IF NOT EXISTS idx_margin_detail_ts_code_trade_date ON margin_detail (ts_code, trade_date DESC);
CREATE INDEX IF NOT EXISTS idx_ths_daily_trade_date ON ths_daily (trade_date);
CREATE INDEX IF NOT EXISTS idx_ths_daily_ts_code_trade_date ON ths_daily (ts_code, trade_date DESC);
CREATE INDEX IF NOT EXISTS idx_dc_index_trade_date ON dc_index (trade_date);
CREATE INDEX IF NOT EXISTS idx_dc_index_ts_code_trade_date ON dc_index (ts_code, trade_date DESC);
CREATE INDEX IF NOT EXISTS idx_dc_daily_trade_date ON dc_daily (trade_date);
CREATE INDEX IF NOT EXISTS idx_dc_daily_ts_code_trade_date ON dc_daily (ts_code, trade_date DESC);
CREATE INDEX IF NOT EXISTS idx_ths_member_trade_date ON ths_member (trade_date);
CREATE INDEX IF NOT EXISTS idx_ths_member_ts_code_trade_date ON ths_member (ts_code, trade_date DESC);
CREATE INDEX IF NOT EXISTS idx_ths_member_con_code_trade_date ON ths_member (con_code, trade_date DESC);
CREATE INDEX IF NOT EXISTS idx_dc_member_trade_date ON dc_member (trade_date);
CREATE INDEX IF NOT EXISTS idx_dc_member_ts_code_trade_date ON dc_member (ts_code, trade_date DESC);
CREATE INDEX IF NOT EXISTS idx_dc_member_con_code_trade_date ON dc_member (con_code, trade_date DESC);
CREATE INDEX IF NOT EXISTS idx_moneyflow_trade_date ON moneyflow (trade_date);
CREATE INDEX IF NOT EXISTS idx_moneyflow_ts_code_trade_date ON moneyflow (ts_code, trade_date DESC);
CREATE INDEX IF NOT EXISTS idx_moneyflow_dc_trade_date ON moneyflow_dc (trade_date);
CREATE INDEX IF NOT EXISTS idx_moneyflow_dc_ts_code_trade_date ON moneyflow_dc (ts_code, trade_date DESC);
CREATE INDEX IF NOT EXISTS idx_moneyflow_ths_trade_date ON moneyflow_ths (trade_date);
CREATE INDEX IF NOT EXISTS idx_moneyflow_ths_ts_code_trade_date ON moneyflow_ths (ts_code, trade_date DESC);
CREATE INDEX IF NOT EXISTS idx_moneyflow_cnt_ths_trade_date ON moneyflow_cnt_ths (trade_date);
CREATE INDEX IF NOT EXISTS idx_moneyflow_cnt_ths_ts_code_trade_date ON moneyflow_cnt_ths (ts_code, trade_date DESC);
CREATE INDEX IF NOT EXISTS idx_moneyflow_ind_ths_trade_date ON moneyflow_ind_ths (trade_date);
CREATE INDEX IF NOT EXISTS idx_moneyflow_ind_ths_ts_code_trade_date ON moneyflow_ind_ths (ts_code, trade_date DESC);
CREATE INDEX IF NOT EXISTS idx_index_daily_trade_date ON index_daily (trade_date);
CREATE INDEX IF NOT EXISTS idx_index_daily_ts_code_trade_date ON index_daily (ts_code, trade_date DESC);
CREATE INDEX IF NOT EXISTS idx_top_list_trade_date ON top_list (trade_date);
CREATE INDEX IF NOT EXISTS idx_top_list_ts_code_trade_date ON top_list (ts_code, trade_date DESC);
CREATE INDEX IF NOT EXISTS idx_top_inst_trade_date ON top_inst (trade_date);
CREATE INDEX IF NOT EXISTS idx_top_inst_ts_code_trade_date ON top_inst (ts_code, trade_date DESC);
CREATE INDEX IF NOT EXISTS idx_fina_indicator_ts_code_ann_date ON fina_indicator (ts_code, ann_date DESC);
CREATE INDEX IF NOT EXISTS idx_fina_indicator_end_date ON fina_indicator (end_date);
CREATE INDEX IF NOT EXISTS idx_forecast_ts_code_ann_date ON forecast (ts_code, ann_date DESC);
CREATE INDEX IF NOT EXISTS idx_forecast_end_date ON forecast (end_date);
CREATE INDEX IF NOT EXISTS idx_express_ts_code_ann_date ON express (ts_code, ann_date DESC);
CREATE INDEX IF NOT EXISTS idx_express_end_date ON express (end_date);
CREATE INDEX IF NOT EXISTS idx_sync_task_state_status ON sync_task_state (status);

SELECT create_hypertable(
    'daily',
    'trade_date',
    chunk_time_interval => INTERVAL '6 months',
    if_not_exists => TRUE
);

SELECT create_hypertable(
    'adj_factor',
    'trade_date',
    chunk_time_interval => INTERVAL '6 months',
    if_not_exists => TRUE
);

SELECT create_hypertable(
    'daily_basic',
    'trade_date',
    chunk_time_interval => INTERVAL '6 months',
    if_not_exists => TRUE
);

SELECT create_hypertable(
    'stk_limit',
    'trade_date',
    chunk_time_interval => INTERVAL '6 months',
    if_not_exists => TRUE
);

SELECT create_hypertable(
    'limit_list_d',
    'trade_date',
    chunk_time_interval => INTERVAL '6 months',
    if_not_exists => TRUE
);

SELECT create_hypertable(
    'limit_list_ths',
    'trade_date',
    chunk_time_interval => INTERVAL '6 months',
    if_not_exists => TRUE
);

SELECT create_hypertable(
    'limit_cpt_list',
    'trade_date',
    chunk_time_interval => INTERVAL '6 months',
    if_not_exists => TRUE
);

SELECT create_hypertable(
    'suspend_d',
    'trade_date',
    chunk_time_interval => INTERVAL '6 months',
    if_not_exists => TRUE
);

SELECT create_hypertable(
    'stock_st',
    'trade_date',
    chunk_time_interval => INTERVAL '6 months',
    if_not_exists => TRUE
);

SELECT create_hypertable(
    'margin_detail',
    'trade_date',
    chunk_time_interval => INTERVAL '6 months',
    if_not_exists => TRUE
);

SELECT create_hypertable(
    'ths_daily',
    'trade_date',
    chunk_time_interval => INTERVAL '6 months',
    if_not_exists => TRUE
);

SELECT create_hypertable(
    'dc_index',
    'trade_date',
    chunk_time_interval => INTERVAL '6 months',
    if_not_exists => TRUE
);

SELECT create_hypertable(
    'dc_daily',
    'trade_date',
    chunk_time_interval => INTERVAL '6 months',
    if_not_exists => TRUE
);

SELECT create_hypertable(
    'ths_member',
    'trade_date',
    chunk_time_interval => INTERVAL '6 months',
    if_not_exists => TRUE
);

SELECT create_hypertable(
    'dc_member',
    'trade_date',
    chunk_time_interval => INTERVAL '6 months',
    if_not_exists => TRUE
);

SELECT create_hypertable(
    'moneyflow',
    'trade_date',
    chunk_time_interval => INTERVAL '6 months',
    if_not_exists => TRUE
);

SELECT create_hypertable(
    'moneyflow_dc',
    'trade_date',
    chunk_time_interval => INTERVAL '6 months',
    if_not_exists => TRUE
);

SELECT create_hypertable(
    'moneyflow_ths',
    'trade_date',
    chunk_time_interval => INTERVAL '6 months',
    if_not_exists => TRUE
);

SELECT create_hypertable(
    'moneyflow_cnt_ths',
    'trade_date',
    chunk_time_interval => INTERVAL '6 months',
    if_not_exists => TRUE
);

SELECT create_hypertable(
    'moneyflow_ind_ths',
    'trade_date',
    chunk_time_interval => INTERVAL '6 months',
    if_not_exists => TRUE
);

SELECT create_hypertable(
    'index_daily',
    'trade_date',
    chunk_time_interval => INTERVAL '6 months',
    if_not_exists => TRUE
);

SELECT create_hypertable(
    'top_list',
    'trade_date',
    chunk_time_interval => INTERVAL '6 months',
    if_not_exists => TRUE
);

SELECT create_hypertable(
    'top_inst',
    'trade_date',
    chunk_time_interval => INTERVAL '6 months',
    if_not_exists => TRUE
);

ALTER TABLE daily SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'ts_code',
    timescaledb.compress_orderby = 'trade_date DESC'
);

ALTER TABLE adj_factor SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'ts_code',
    timescaledb.compress_orderby = 'trade_date DESC'
);

ALTER TABLE daily_basic SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'ts_code',
    timescaledb.compress_orderby = 'trade_date DESC'
);

ALTER TABLE stk_limit SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'ts_code',
    timescaledb.compress_orderby = 'trade_date DESC'
);

ALTER TABLE limit_list_d SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'ts_code',
    timescaledb.compress_orderby = 'trade_date DESC'
);

ALTER TABLE limit_list_ths SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'ts_code',
    timescaledb.compress_orderby = 'trade_date DESC'
);

ALTER TABLE limit_cpt_list SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'ts_code',
    timescaledb.compress_orderby = 'trade_date DESC'
);

ALTER TABLE suspend_d SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'ts_code',
    timescaledb.compress_orderby = 'trade_date DESC'
);

ALTER TABLE stock_st SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'ts_code',
    timescaledb.compress_orderby = 'trade_date DESC'
);

ALTER TABLE margin_detail SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'ts_code',
    timescaledb.compress_orderby = 'trade_date DESC'
);

ALTER TABLE ths_daily SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'ts_code',
    timescaledb.compress_orderby = 'trade_date DESC'
);

ALTER TABLE dc_index SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'ts_code',
    timescaledb.compress_orderby = 'trade_date DESC'
);

ALTER TABLE dc_daily SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'ts_code',
    timescaledb.compress_orderby = 'trade_date DESC'
);

ALTER TABLE ths_member SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'ts_code',
    timescaledb.compress_orderby = 'trade_date DESC'
);

ALTER TABLE dc_member SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'ts_code',
    timescaledb.compress_orderby = 'trade_date DESC'
);

ALTER TABLE moneyflow SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'ts_code',
    timescaledb.compress_orderby = 'trade_date DESC'
);

ALTER TABLE moneyflow_dc SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'ts_code',
    timescaledb.compress_orderby = 'trade_date DESC'
);

ALTER TABLE moneyflow_ths SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'ts_code',
    timescaledb.compress_orderby = 'trade_date DESC'
);

ALTER TABLE moneyflow_cnt_ths SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'ts_code',
    timescaledb.compress_orderby = 'trade_date DESC'
);

ALTER TABLE moneyflow_ind_ths SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'ts_code',
    timescaledb.compress_orderby = 'trade_date DESC'
);

ALTER TABLE index_daily SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'ts_code',
    timescaledb.compress_orderby = 'trade_date DESC'
);

ALTER TABLE top_list SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'ts_code',
    timescaledb.compress_orderby = 'trade_date DESC'
);

ALTER TABLE top_inst SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'ts_code',
    timescaledb.compress_orderby = 'trade_date DESC'
);

SELECT add_compression_policy('daily', INTERVAL '30 days', if_not_exists => TRUE);
SELECT add_compression_policy('adj_factor', INTERVAL '30 days', if_not_exists => TRUE);
SELECT add_compression_policy('daily_basic', INTERVAL '30 days', if_not_exists => TRUE);
SELECT add_compression_policy('stk_limit', INTERVAL '30 days', if_not_exists => TRUE);
SELECT add_compression_policy('limit_list_d', INTERVAL '30 days', if_not_exists => TRUE);
SELECT add_compression_policy('limit_list_ths', INTERVAL '30 days', if_not_exists => TRUE);
SELECT add_compression_policy('limit_cpt_list', INTERVAL '30 days', if_not_exists => TRUE);
SELECT add_compression_policy('suspend_d', INTERVAL '30 days', if_not_exists => TRUE);
SELECT add_compression_policy('stock_st', INTERVAL '30 days', if_not_exists => TRUE);
SELECT add_compression_policy('margin_detail', INTERVAL '30 days', if_not_exists => TRUE);
SELECT add_compression_policy('ths_daily', INTERVAL '30 days', if_not_exists => TRUE);
SELECT add_compression_policy('dc_index', INTERVAL '30 days', if_not_exists => TRUE);
SELECT add_compression_policy('dc_daily', INTERVAL '30 days', if_not_exists => TRUE);
SELECT add_compression_policy('ths_member', INTERVAL '30 days', if_not_exists => TRUE);
SELECT add_compression_policy('dc_member', INTERVAL '30 days', if_not_exists => TRUE);
SELECT add_compression_policy('moneyflow', INTERVAL '30 days', if_not_exists => TRUE);
SELECT add_compression_policy('moneyflow_dc', INTERVAL '30 days', if_not_exists => TRUE);
SELECT add_compression_policy('moneyflow_ths', INTERVAL '30 days', if_not_exists => TRUE);
SELECT add_compression_policy('moneyflow_cnt_ths', INTERVAL '30 days', if_not_exists => TRUE);
SELECT add_compression_policy('moneyflow_ind_ths', INTERVAL '30 days', if_not_exists => TRUE);
SELECT add_compression_policy('index_daily', INTERVAL '30 days', if_not_exists => TRUE);
SELECT add_compression_policy('top_list', INTERVAL '30 days', if_not_exists => TRUE);
SELECT add_compression_policy('top_inst', INTERVAL '30 days', if_not_exists => TRUE);

-- Idempotent migrations for existing deployments.
-- Safe to re-run; no-ops on fresh installs (where the CREATE TABLE above
-- already encodes the target state).
ALTER TABLE stock_basic ADD COLUMN IF NOT EXISTS fullname TEXT;
ALTER TABLE stock_basic ADD COLUMN IF NOT EXISTS enname TEXT;
ALTER TABLE stock_basic ADD COLUMN IF NOT EXISTS exchange TEXT;
ALTER TABLE stock_basic ADD COLUMN IF NOT EXISTS curr_type TEXT;
ALTER TABLE stock_basic ADD COLUMN IF NOT EXISTS delist_date DATE;
ALTER TABLE stock_basic ADD COLUMN IF NOT EXISTS is_hs TEXT;

ALTER TABLE suspend_d DROP CONSTRAINT IF EXISTS suspend_d_ts_code_trade_date_key;
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conrelid = 'suspend_d'::regclass
          AND conname = 'suspend_d_ts_code_trade_date_suspend_type_key'
    ) THEN
        ALTER TABLE suspend_d
            ADD CONSTRAINT suspend_d_ts_code_trade_date_suspend_type_key
            UNIQUE (ts_code, trade_date, suspend_type);
    END IF;
END $$;

UPDATE fina_indicator SET update_flag = '0' WHERE update_flag IS NULL;
ALTER TABLE fina_indicator ALTER COLUMN update_flag SET DEFAULT '0';
ALTER TABLE fina_indicator ALTER COLUMN update_flag SET NOT NULL;
