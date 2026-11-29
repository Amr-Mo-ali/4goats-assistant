"""Private knowledge database connection types and explicit connection factory."""

from collections.abc import Callable
from typing import TypeVar, cast

import psycopg

Row = tuple[object, ...]


Connection = psycopg.Connection[Row]


ConnectionFactory = Callable[[], Connection]


T = TypeVar("T")


def connect_from_env() -> Connection:
    """Read libpq's standard PG* environment/service configuration, never log it."""
    return cast(Connection, psycopg.connect(connect_timeout=5))
