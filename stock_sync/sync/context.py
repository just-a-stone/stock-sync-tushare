from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.engine import Engine

from stock_sync.config import Settings, get_settings
from stock_sync.db.schema import create_db_engine
from stock_sync.tushare import TushareClient


@dataclass
class SyncContext:
    settings: Settings
    engine: Engine
    client: TushareClient

    @classmethod
    def default(cls, settings: Settings | None = None) -> SyncContext:
        settings = settings or get_settings()
        return cls(
            settings=settings,
            engine=create_db_engine(settings),
            client=TushareClient(settings=settings),
        )
