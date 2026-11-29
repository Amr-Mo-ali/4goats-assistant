"""Sanitized storage outcomes exposed without importing a database driver."""


class CatalogStorageError(Exception):
    message = "publication storage operation failed; its commit outcome may be unknown"

    def __init__(self) -> None:
        super().__init__(self.message)


class CatalogSchemaError(CatalogStorageError):
    message = "publication catalog schema is missing or incompatible; initialize it explicitly"


class InvalidStoredPublication(CatalogStorageError):
    message = "stored publication is invalid or its content digest does not match"


class CatalogIdentityCollision(CatalogStorageError):
    message = "catalog identity locator collision; no identity substitution is permitted"
