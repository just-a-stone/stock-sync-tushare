class StockSyncError(Exception):
    """Base exception for expected stock-sync failures."""


class ConfigurationError(StockSyncError):
    """Raised when required runtime configuration is missing or invalid."""


class TushareApiError(StockSyncError):
    """Raised when the configured Tushare API returns an error response."""


class TushareRateLimitError(TushareApiError):
    """Raised when the configured Tushare API asks the caller to slow down."""


class SchemaMismatch(StockSyncError):
    """Raised when a Tushare response does not match expected columns."""


class DataQualityError(StockSyncError):
    """Raised when fetched data violates local quality checks."""


class WaitingDataError(StockSyncError):
    """Raised when a trading day should have data but Tushare returns none."""


class CompressedChunkError(StockSyncError):
    """Raised when rewriting compressed TimescaleDB chunks needs explicit approval."""
