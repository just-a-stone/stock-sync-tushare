from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from sqlalchemy import text
from sqlalchemy.engine import Connection

from stock_sync.db.writer import quote_ident
from stock_sync.exceptions import CompressedChunkError


@dataclass(frozen=True)
class CompressedChunk:
    schema_name: str
    chunk_name: str


def compressed_chunks_for_range(
    conn: Connection,
    table_name: str,
    start_date: date,
    end_date: date,
) -> list[CompressedChunk]:
    rows = conn.execute(
        text(
            """
            SELECT chunk_schema, chunk_name
            FROM timescaledb_information.chunks
            WHERE hypertable_schema = 'public'
              AND hypertable_name = :table_name
              AND is_compressed
              AND range_start < (CAST(:end_date AS date) + INTERVAL '1 day')
              AND range_end > CAST(:start_date AS date)
            ORDER BY chunk_name
            """
        ),
        {"table_name": table_name, "start_date": start_date, "end_date": end_date},
    ).all()
    return [CompressedChunk(schema_name=row.chunk_schema, chunk_name=row.chunk_name) for row in rows]


def ensure_rewrite_allowed(
    conn: Connection,
    table_name: str,
    start_date: date,
    end_date: date,
    *,
    allow_decompress: bool,
) -> list[CompressedChunk]:
    chunks = compressed_chunks_for_range(conn, table_name, start_date, end_date)
    if chunks and not allow_decompress:
        chunk_names = ", ".join(chunk.chunk_name for chunk in chunks)
        raise CompressedChunkError(
            f"{table_name} range {start_date.isoformat()} to {end_date.isoformat()} includes compressed chunks: {chunk_names}"
        )
    return chunks


def decompress_chunks(conn: Connection, chunks: list[CompressedChunk]) -> int:
    for chunk in chunks:
        qualified_name = f"{quote_ident(chunk.schema_name)}.{quote_ident(chunk.chunk_name)}"
        conn.execute(text(f"SELECT decompress_chunk('{qualified_name}'::regclass, if_compressed => TRUE)"))
    return len(chunks)
