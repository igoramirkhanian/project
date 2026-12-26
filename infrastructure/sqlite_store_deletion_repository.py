import sqlite3
from typing import cast
from uuid import UUID

from application.store_deletion_repository import StoreDeletionRepository
from application.unit_of_work import UnitOfWork


class SQLiteStoreDeletionRepository(StoreDeletionRepository):
    def __init__(
        self,
        unit_of_work: UnitOfWork,
    ):
        self.unit_of_work = unit_of_work

    def delete_store(self, store_id: UUID) -> bool:
        with self.unit_of_work.transaction() as connection:
            db = cast(sqlite3.Connection, connection)
            store_id_value = str(store_id)

            store = db.execute(
                "SELECT 1 FROM stores WHERE id = ?",
                (store_id_value,),
            ).fetchone()

            if store is None:
                return False

            existing_tables = {row[0] for row in db.execute("""
                    SELECT name
                    FROM sqlite_master
                    WHERE type = 'table'
                    """).fetchall()}

            delete_queries = (
                (
                    "credential_rotation_requests",
                    "DELETE FROM credential_rotation_requests WHERE store_id = ?",
                ),
                (
                    "credential_recovery_requests",
                    "DELETE FROM credential_recovery_requests WHERE store_id = ?",
                ),
                (
                    "store_registration_requests",
                    "DELETE FROM store_registration_requests WHERE store_id = ?",
                ),
                (
                    "store_credentials",
                    "DELETE FROM store_credentials WHERE store_id = ?",
                ),
                ("purchases", "DELETE FROM purchases WHERE store_id = ?"),
                ("bonus_ledger", "DELETE FROM bonus_ledger WHERE store_id = ?"),
                (
                    "bonus_ledger_metadata",
                    "DELETE FROM bonus_ledger_metadata WHERE store_id = ?",
                ),
                (
                    "bonus_calculations",
                    "DELETE FROM bonus_calculations WHERE store_id = ?",
                ),
                (
                    "client_bonus_balances",
                    "DELETE FROM client_bonus_balances WHERE store_id = ?",
                ),
            )

            for table, query in delete_queries:
                if table in existing_tables:
                    db.execute(query, (store_id_value,))

            db.execute(
                "DELETE FROM stores WHERE id = ?",
                (store_id_value,),
            )

            return True
