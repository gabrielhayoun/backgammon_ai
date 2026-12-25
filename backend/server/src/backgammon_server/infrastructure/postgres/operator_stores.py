"""The PostgreSQL stores of the paid models' guards: the usage and the settings (BG-65).

Neither store is part of a unit of work: each method is one short transaction of its
own, so that a call's record is written after the decision it served, and the kill
switch is read without holding anything.

- :class:`PostgresLlmUsageStore` writes a row of ``llm_usage`` per call, sums the costs
  of a span of time, totals them per model, and removes the old rows;
- :class:`PostgresOperatorSettingsStore` reads and upserts ``operator_settings``.

Every statement runs inside :func:`~backgammon_server.infrastructure.postgres.errors.
storage_errors`, and every row read goes through the readers, like the repositories'.
"""

from collections.abc import Iterable
from datetime import datetime
from decimal import Decimal

from sqlalchemy import RowMapping, delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backgammon_server.application.llm_usage import (
    LlmUsage,
    OperatorSetting,
    UsageTotal,
)
from backgammon_server.infrastructure.postgres import tables
from backgammon_server.infrastructure.postgres.errors import storage_errors
from backgammon_server.infrastructure.postgres.readers import (
    CodecError,
    as_int,
    as_moment,
    as_text,
    field,
)
from backgammon_server.infrastructure.postgres.rows import Row

__all__ = [
    "PostgresLlmUsageStore",
    "PostgresOperatorSettingsStore",
    "setting_of",
    "usage_row",
]


def usage_row(usage: LlmUsage) -> dict[str, object]:
    """Return the ``llm_usage`` row of a call's record; its id is the database's.

    :param usage: The record.
    """
    tokens = usage.tokens
    return {
        "recorded_at": usage.recorded_at,
        "match_id": usage.match_id,
        "provider": usage.provider,
        "model": usage.model,
        "effort": usage.effort,
        "input_tokens": None if tokens is None else tokens.input,
        "output_tokens": None if tokens is None else tokens.output,
        "cache_write_tokens": None if tokens is None else tokens.cache_write,
        "cache_read_tokens": None if tokens is None else tokens.cache_read,
        "cost_usd": usage.cost_usd,
        "outcome": usage.outcome,
        "latency_ms": usage.latency_ms,
    }


def setting_of(row: Row) -> OperatorSetting:
    """Return the setting an ``operator_settings`` row holds.

    :param row: The row.
    :raises CodecError: If a column cannot be read.
    """
    where = "an operator_settings row"
    return OperatorSetting(
        key=as_text(field(row, "key", where), f"{where}.key"),
        value=as_text(field(row, "value", where), f"{where}.value"),
        updated_at=as_moment(field(row, "updated_at", where), f"{where}.updated_at"),
    )


class PostgresLlmUsageStore:
    """The record of the paid calls, in ``llm_usage``.

    :param sessions: The factory of the database's sessions.
    """

    __slots__ = ("_sessions",)

    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        """Keep the session factory."""
        self._sessions = sessions

    async def add(self, usage: LlmUsage) -> None:
        """Insert the call's row, in a transaction of its own.

        :param usage: The record.
        :raises StorageError: If the database fails.
        """
        with storage_errors():
            async with self._sessions() as session, session.begin():
                await session.execute(insert(tables.llm_usage), [usage_row(usage)])

    async def spent(self, *, since: datetime, until: datetime) -> float:
        """Return what the calls recorded from ``since`` to just before ``until`` cost.

        :param since: The first instant counted.
        :param until: The first instant not counted.
        :raises StorageError: If the database fails.
        """
        usage = tables.llm_usage
        statement = select(func.coalesce(func.sum(usage.c.cost_usd), 0)).where(
            usage.c.recorded_at >= since, usage.c.recorded_at < until
        )
        with storage_errors():
            async with self._sessions() as session:
                total = (await session.execute(statement)).scalar_one()
        return float(total)

    async def totals(
        self, *, since: datetime, until: datetime
    ) -> tuple[UsageTotal, ...]:
        """Return the calls recorded from ``since`` to just before ``until``, per model.

        :param since: The first instant counted.
        :param until: The first instant not counted.
        :raises StorageError: If the database fails.
        """
        usage = tables.llm_usage
        statement = (
            select(
                usage.c.provider,
                usage.c.model,
                func.count().label("calls"),
                func.sum(usage.c.cost_usd).label("cost_usd"),
            )
            .where(usage.c.recorded_at >= since, usage.c.recorded_at < until)
            .group_by(usage.c.provider, usage.c.model)
            .order_by(usage.c.provider, usage.c.model)
        )
        with storage_errors():
            async with self._sessions() as session:
                rows = _mappings((await session.execute(statement)).mappings().all())
        where = "an llm_usage total"
        return tuple(
            UsageTotal(
                provider=as_text(field(row, "provider", where), f"{where}.provider"),
                model=as_text(field(row, "model", where), f"{where}.model"),
                calls=as_int(field(row, "calls", where), f"{where}.calls"),
                cost_usd=_dollars(field(row, "cost_usd", where), f"{where}.cost_usd"),
            )
            for row in rows
        )

    async def remove_before(self, cutoff: datetime) -> int:
        """Delete the rows of the calls that ended before ``cutoff``.

        :param cutoff: The first instant kept.
        :return: How many rows were deleted.
        :raises StorageError: If the database fails.
        """
        usage = tables.llm_usage
        statement = (
            delete(usage).where(usage.c.recorded_at < cutoff).returning(usage.c.id)
        )
        with storage_errors():
            async with self._sessions() as session, session.begin():
                removed = (await session.execute(statement)).all()
        return len(removed)


class PostgresOperatorSettingsStore:
    """The operator's live settings, in ``operator_settings``.

    :param sessions: The factory of the database's sessions.
    """

    __slots__ = ("_sessions",)

    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        """Keep the session factory."""
        self._sessions = sessions

    async def get(self, key: str) -> OperatorSetting | None:
        """Return the setting stored under ``key``, or ``None``.

        :param key: Its name.
        :raises StorageError: If the database fails.
        :raises CodecError: If the row cannot be read.
        """
        settings = tables.operator_settings
        statement = select(settings).where(settings.c.key == key)
        with storage_errors():
            async with self._sessions() as session:
                rows = _mappings((await session.execute(statement)).mappings().all())
        return setting_of(rows[0]) if rows else None

    async def put(self, setting: OperatorSetting) -> None:
        """Insert the setting, or replace the value stored under its key.

        :param setting: The setting.
        :raises StorageError: If the database fails.
        """
        statement = insert(tables.operator_settings).values(
            key=setting.key, value=setting.value, updated_at=setting.updated_at
        )
        upsert = statement.on_conflict_do_update(
            index_elements=[tables.operator_settings.c.key],
            set_={
                "value": statement.excluded.value,
                "updated_at": statement.excluded.updated_at,
            },
        )
        with storage_errors():
            async with self._sessions() as session, session.begin():
                await session.execute(upsert)


def _mappings(rows: Iterable[RowMapping]) -> list[Row]:
    """Return rows as mappings of column names to values."""
    return [{str(column): value for column, value in row.items()} for row in rows]


def _dollars(value: object, where: str) -> float:
    """Return an amount of US dollars as the database hands it back.

    :raises CodecError: If it is not a number.
    """
    if isinstance(value, bool) or not isinstance(value, int | float | Decimal):
        msg = f"{where}: expected an amount of US dollars, not {type(value).__name__}"
        raise CodecError(msg)
    return float(value)
