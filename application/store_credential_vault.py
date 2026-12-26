from typing import Protocol


class StoreCredentialVault(Protocol):
    def delete(self, store_id: str) -> bool:
        """Delete the stored API credential for a store."""
        ...
