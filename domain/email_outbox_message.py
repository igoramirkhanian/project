from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from uuid import UUID, uuid4

from domain.email_outbox_status import EmailOutboxStatus

RETRY_DELAYS = (
    timedelta(minutes=1),
    timedelta(minutes=5),
    timedelta(minutes=15),
)

MAX_ATTEMPTS = len(RETRY_DELAYS) + 1
PROCESSING_TIMEOUT = timedelta(seconds=60)


@dataclass(frozen=True)
class EmailOutboxMessage:
    id: UUID
    recipient_email: str
    encrypted_payload: str
    created_at: datetime
    next_attempt_at: datetime
    attempts: int = 0
    status: EmailOutboxStatus = EmailOutboxStatus.PENDING
    sent_at: datetime | None = None
    last_error_code: str | None = None
    claimed_at: datetime | None = None

    @classmethod
    def create(
        cls,
        recipient_email: str,
        encrypted_payload: str,
        now: datetime,
    ) -> "EmailOutboxMessage":
        return cls(
            id=uuid4(),
            recipient_email=recipient_email,
            encrypted_payload=encrypted_payload,
            created_at=now,
            next_attempt_at=now,
        )

    def claim(self, now: datetime) -> "EmailOutboxMessage":
        if (
            self.status != EmailOutboxStatus.PENDING
            or now < self.next_attempt_at
            or self.attempts >= MAX_ATTEMPTS
        ):
            return self

        return replace(
            self,
            attempts=self.attempts + 1,
            status=EmailOutboxStatus.PROCESSING,
            claimed_at=now,
        )

    def release_expired_claim(self, now: datetime) -> "EmailOutboxMessage":
        if (
            self.status != EmailOutboxStatus.PROCESSING
            or self.claimed_at is None
            or now < self.claimed_at + PROCESSING_TIMEOUT
        ):
            return self

        if self.attempts >= MAX_ATTEMPTS:
            return replace(
                self,
                status=EmailOutboxStatus.FAILED,
                claimed_at=None,
                last_error_code="processing_timeout",
            )

        return replace(
            self,
            status=EmailOutboxStatus.PENDING,
            claimed_at=None,
            next_attempt_at=now,
            last_error_code="processing_timeout",
        )

    def mark_sent(self, now: datetime) -> "EmailOutboxMessage":
        if self.status != EmailOutboxStatus.PROCESSING or self.attempts == 0:
            return self

        return replace(
            self,
            status=EmailOutboxStatus.SENT,
            sent_at=now,
            claimed_at=None,
            last_error_code=None,
        )

    def fail_permanently(
        self,
        error_code: str,
    ) -> "EmailOutboxMessage":
        if self.status != EmailOutboxStatus.PROCESSING or self.attempts == 0:
            return self

        return replace(
            self,
            status=EmailOutboxStatus.FAILED,
            claimed_at=None,
            last_error_code=error_code,
        )

    def register_failure(
        self,
        now: datetime,
        error_code: str,
    ) -> "EmailOutboxMessage":
        if self.status != EmailOutboxStatus.PROCESSING or self.attempts == 0:
            return self

        if self.attempts >= MAX_ATTEMPTS:
            return replace(
                self,
                status=EmailOutboxStatus.FAILED,
                claimed_at=None,
                last_error_code=error_code,
            )

        retry_delay = RETRY_DELAYS[self.attempts - 1]

        return replace(
            self,
            status=EmailOutboxStatus.PENDING,
            claimed_at=None,
            next_attempt_at=now + retry_delay,
            last_error_code=error_code,
        )
