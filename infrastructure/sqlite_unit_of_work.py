import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


class SQLiteUnitOfWork:
    def __init__(self, database_path: str | Path):
        self.database_path = str(database_path)
        self.connection: sqlite3.Connection | None = None

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        if self.connection is not None:
            raise RuntimeError("Transaction is already active")

        connection = sqlite3.connect(self.database_path)
        self.connection = connection

        try:
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute("BEGIN IMMEDIATE")
            yield connection
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()
            self.connection = None
