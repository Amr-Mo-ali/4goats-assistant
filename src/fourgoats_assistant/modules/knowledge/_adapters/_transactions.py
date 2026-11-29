"""Private transaction ownership shared inside knowledge storage only."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager

import psycopg
from psycopg import IsolationLevel

from fourgoats_assistant.modules.knowledge._adapters._database import (
    Connection,
    ConnectionFactory,
    T,
)
from fourgoats_assistant.modules.knowledge.errors import CatalogStorageError


class PostgresTransactions:
    _connect: ConnectionFactory

    def _run(self, operation: Callable[[Connection], T]) -> T:
        try:
            with self._owned_connection() as connection:
                connection.autocommit = False
                connection.isolation_level = IsolationLevel.READ_COMMITTED
                connection.execute("SET LOCAL TIME ZONE 'UTC'")
                connection.execute("SET LOCAL statement_timeout = '5s'")
                connection.execute("SET LOCAL lock_timeout = '5s'")
                connection.execute("SET LOCAL idle_in_transaction_session_timeout = '5s'")
                return operation(connection)
        except psycopg.Error:
            pass
        # Exit commits before returning. Driver exceptions never escape this boundary.
        raise CatalogStorageError()

    @contextmanager
    def _owned_connection(self) -> Iterator[Connection]:
        connection = self._connect()
        committed = False
        cleanup_failed = False
        try:
            yield connection
            connection.commit()
            committed = True
        finally:
            if not committed:
                try:
                    connection.rollback()
                except psycopg.Error:
                    cleanup_failed = True
            try:
                connection.close()
            except psycopg.Error:
                cleanup_failed = True
        # A primary exception propagates after cleanup; a cleanup-only failure is also an error.
        if cleanup_failed:
            raise CatalogStorageError()
