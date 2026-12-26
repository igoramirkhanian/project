# mypy: ignore-errors
from unittest.mock import Mock

from api.credential_recovery_routes import (
    confirm_credential_recovery,
    create_credential_recovery,
    get_credential_recovery_status,
)
from api.credential_rotation_routes import (
    confirm_credential_rotation,
    create_credential_rotation,
    get_credential_rotation_status,
)
from api.email_payload_cipher_provider import get_email_payload_cipher
from api.main import (
    add_purchases,
    change_store_status,
    confirm_store_registration,
    create_store_credential,
    get_store_purchases,
    recast_values,
    register_store,
    revoke_store_credential,
)
from api.store_registration_routes import (
    create_store_registration,
    get_store_registration_status,
    resend_store_registration_confirmation,
)
from application.apply_accruals_use_case import ApplyAccrualsUseCase
from application.create_store_registration_request_use_case import (
    CreateStoreRegistrationRequestUseCase,
)
from application.email_outbox_repository import EmailOutboxRepository
from application.recast_service import RecastService
from application.resend_store_registration_confirmation_use_case import (
    ResendStoreRegistrationConfirmationUseCase,
)
from application.send_pending_emails_use_case import SendPendingEmailsUseCase
from application.store_credential_repository import StoreCredentialRepository
from application.store_registration_request_repository import (
    StoreRegistrationRequestRepository,
)
from application.store_repository import StoreRepository
from domain.client import Client
from domain.store_registration_request import StoreRegistrationRequest
from infrastructure.decimal_distribution import DecimalDistributionCalculator
from infrastructure.numpy_dask_distribution import NumpyDaskDistributionCalculator
from infrastructure.smtp_email_sender_provider import get_smtp_email_sender
from infrastructure.sqlite_email_outbox_repository import (
    SQLiteEmailOutboxRepository,
)
from infrastructure.sqlite_purchase_repository import SQLitePurchaseRepository
from infrastructure.sqlite_store_credential_repository import (
    SQLiteStoreCredentialRepository,
)
from infrastructure.sqlite_store_registration_request_repository import (
    SQLiteStoreRegistrationRequestRepository,
)
from infrastructure.sqlite_store_repository import SQLiteStoreRepository

ApplyAccrualsUseCase  # noqa: B018  # pyright: ignore[reportUnusedExpression]
CreateStoreRegistrationRequestUseCase  # noqa: B018  # pyright: ignore[reportUnusedExpression]
ResendStoreRegistrationConfirmationUseCase  # noqa: B018  # pyright: ignore[reportUnusedExpression]
SendPendingEmailsUseCase  # noqa: B018  # pyright: ignore[reportUnusedExpression]
RecastService  # noqa: B018  # pyright: ignore[reportUnusedExpression]

EmailOutboxRepository.get_due  # noqa: B018  # pyright: ignore[reportUnusedExpression]
EmailOutboxRepository.count_sent_since  # noqa: B018  # pyright: ignore[reportUnusedExpression]
EmailOutboxRepository.get_latest_sent_at  # noqa: B018  # pyright: ignore[reportUnusedExpression]
StoreRegistrationRequestRepository.get_by_token_hash  # noqa: B018  # pyright: ignore[reportUnusedExpression]

StoreRegistrationRequest.register_failed_attempt  # noqa: B018  # pyright: ignore[reportUnusedExpression]
StoreRegistrationRequest.mark_expired  # noqa: B018  # pyright: ignore[reportUnusedExpression]
StoreRegistrationRequest.mark_verified  # noqa: B018  # pyright: ignore[reportUnusedExpression]

get_email_payload_cipher  # noqa: B018  # pyright: ignore[reportUnusedExpression]
get_smtp_email_sender  # noqa: B018  # pyright: ignore[reportUnusedExpression]

StoreCredentialRepository.get_by_store_id  # noqa: B018  # pyright: ignore[reportUnusedExpression]
StoreRepository.get_by_email  # noqa: B018  # pyright: ignore[reportUnusedExpression]

SQLiteEmailOutboxRepository  # noqa: B018  # pyright: ignore[reportUnusedExpression]
SQLiteEmailOutboxRepository.get_due  # noqa: B018  # pyright: ignore[reportUnusedExpression]
SQLiteEmailOutboxRepository.count_sent_since  # noqa: B018  # pyright: ignore[reportUnusedExpression]
SQLiteEmailOutboxRepository.get_latest_sent_at  # noqa: B018  # pyright: ignore[reportUnusedExpression]

SQLiteStoreRegistrationRequestRepository  # noqa: B018  # pyright: ignore[reportUnusedExpression]
SQLiteStoreRegistrationRequestRepository.get_by_token_hash  # noqa: B018  # pyright: ignore[reportUnusedExpression]

Client  # noqa: B018  # pyright: ignore[reportUnusedExpression]
DecimalDistributionCalculator  # noqa: B018  # pyright: ignore[reportUnusedExpression]
NumpyDaskDistributionCalculator  # noqa: B018  # pyright: ignore[reportUnusedExpression]
SQLitePurchaseRepository.get_active_by_store  # noqa: B018  # pyright: ignore[reportUnusedExpression]
SQLiteStoreCredentialRepository.get_by_store_id  # noqa: B018  # pyright: ignore[reportUnusedExpression]
SQLiteStoreRepository.get_by_email  # noqa: B018  # pyright: ignore[reportUnusedExpression]

__all__ = [
    "add_purchases",
    "change_store_status",
    "confirm_store_registration",
    "create_store_credential",
    "get_store_purchases",
    "recast_values",
    "register_store",
    "revoke_store_credential",
]

Mock.return_value  # noqa: B018  # pyright: ignore[reportUnusedExpression]
Mock.side_effect  # noqa: B018  # pyright: ignore[reportUnusedExpression]

create_store_registration  # noqa: B018  # pyright: ignore[reportUnusedExpression]
get_store_registration_status  # noqa: B018  # pyright: ignore[reportUnusedExpression]
resend_store_registration_confirmation  # noqa: B018  # pyright: ignore[reportUnusedExpression]

create_credential_rotation  # noqa: B018  # pyright: ignore[reportUnusedExpression]
confirm_credential_rotation  # noqa: B018  # pyright: ignore[reportUnusedExpression]

get_credential_rotation_status  # noqa: B018  # pyright: ignore[reportUnusedExpression]

create_credential_recovery  # noqa: B018  # pyright: ignore[reportUnusedExpression]

confirm_credential_recovery  # noqa: B018  # pyright: ignore[reportUnusedExpression]

get_credential_recovery_status  # noqa: B018  # pyright: ignore[reportUnusedExpression]

# Pytest TypedDict key and autouse fixture (false positives).
confirm  # noqa: B018, F821  # pyright: ignore[reportUnusedExpression, reportUndefinedVariable]  # type: ignore[name-defined]
isolate_store_api_key  # noqa: B018, F821  # pyright: ignore[reportUnusedExpression, reportUndefinedVariable]  # type: ignore[name-defined]

# urllib override: method and required signature parameters.
redirect_request  # noqa: B018, F821  # pyright: ignore[reportUnusedExpression, reportUndefinedVariable]  # type: ignore[name-defined]
msg  # noqa: B018, F821  # pyright: ignore[reportUnusedExpression, reportUndefinedVariable]  # type: ignore[name-defined]
newurl  # noqa: B018, F821  # pyright: ignore[reportUnusedExpression, reportUndefinedVariable]  # type: ignore[name-defined]

# HTTP server callbacks and test response methods are invoked dynamically.
do_POST  # noqa: B018, F821  # type: ignore[name-defined]
do_GET  # noqa: B018, F821  # type: ignore[name-defined]
log_message  # noqa: B018, F821  # type: ignore[name-defined]
format  # noqa: B018, F821  # type: ignore[name-defined]
read  # noqa: B018, F821  # type: ignore[name-defined]
