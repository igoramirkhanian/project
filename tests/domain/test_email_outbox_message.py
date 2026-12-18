from datetime import UTC, datetime, timedelta

from domain.email_outbox_message import (
    MAX_ATTEMPTS,
    PROCESSING_TIMEOUT,
    EmailOutboxMessage,
)
from domain.email_outbox_status import EmailOutboxStatus


def create_message() -> EmailOutboxMessage:
    now = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)
    return EmailOutboxMessage.create(
        recipient_email="store@example.com",
        encrypted_payload="encrypted-content",
        now=now,
    )


def test_create_message_sets_initial_values():
    now = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)

    message = EmailOutboxMessage.create(
        recipient_email="store@example.com",
        encrypted_payload="encrypted-content",
        now=now,
    )

    assert message.recipient_email == "store@example.com"
    assert message.encrypted_payload == "encrypted-content"
    assert message.created_at == now
    assert message.next_attempt_at == now
    assert message.attempts == 0
    assert message.status == EmailOutboxStatus.PENDING
    assert message.sent_at is None
    assert message.claimed_at is None


def test_claim_increments_attempt_count_and_sets_processing_status():
    message = create_message()

    claimed = message.claim(message.created_at)

    assert claimed.attempts == 1
    assert claimed.status == EmailOutboxStatus.PROCESSING
    assert claimed.claimed_at == message.created_at
    assert message.attempts == 0
    assert message.status == EmailOutboxStatus.PENDING


def test_claim_is_rejected_before_scheduled_time():
    message = create_message()

    claimed = message.claim(message.next_attempt_at - timedelta(seconds=1))

    assert claimed == message


def test_claim_is_rejected_while_message_is_processing():
    message = create_message()
    claimed = message.claim(message.created_at)

    assert claimed.claim(message.created_at) == claimed


def test_claim_is_rejected_after_message_is_sent():
    message = create_message()
    claimed = message.claim(message.created_at)
    sent = claimed.mark_sent(message.created_at)

    assert sent.claim(message.created_at) == sent


def test_claim_is_rejected_after_maximum_attempts():
    message = create_message()

    exhausted = message.__class__(
        **{
            **message.__dict__,
            "attempts": MAX_ATTEMPTS,
        }
    )

    assert exhausted.claim(exhausted.next_attempt_at) == exhausted


def test_mark_sent_records_success_time():
    message = create_message()
    claimed = message.claim(message.created_at)
    sent_at = message.created_at + timedelta(seconds=10)

    updated = claimed.mark_sent(sent_at)

    assert updated.status == EmailOutboxStatus.SENT
    assert updated.sent_at == sent_at
    assert updated.claimed_at is None
    assert updated.last_error_code is None


def test_mark_sent_is_rejected_without_claim():
    message = create_message()

    assert message.mark_sent(message.created_at) == message


def test_first_failure_schedules_retry_after_one_minute():
    message = create_message()
    claimed = message.claim(message.created_at)
    failed_at = message.created_at + timedelta(seconds=5)

    updated = claimed.register_failure(
        failed_at,
        "smtp_temporary_failure",
    )

    assert updated.status == EmailOutboxStatus.PENDING
    assert updated.attempts == 1
    assert updated.claimed_at is None
    assert updated.next_attempt_at == failed_at + timedelta(minutes=1)
    assert updated.last_error_code == "smtp_temporary_failure"


def test_second_failure_schedules_retry_after_five_minutes():
    message = create_message()
    first_claim = message.claim(message.created_at)
    first_failure_time = message.created_at + timedelta(seconds=5)

    after_first_failure = first_claim.register_failure(
        first_failure_time,
        "smtp_temporary_failure",
    )

    second_claim = after_first_failure.claim(after_first_failure.next_attempt_at)

    second_failure_time = after_first_failure.next_attempt_at
    updated = second_claim.register_failure(
        second_failure_time,
        "smtp_temporary_failure",
    )

    assert updated.next_attempt_at == second_failure_time + timedelta(minutes=5)


def test_third_failure_schedules_retry_after_fifteen_minutes():
    message = create_message()
    current = message

    for _ in range(2):
        current = current.claim(current.next_attempt_at)
        current = current.register_failure(
            current.next_attempt_at,
            "smtp_temporary_failure",
        )

    current = current.claim(current.next_attempt_at)
    failure_time = current.next_attempt_at

    updated = current.register_failure(
        failure_time,
        "smtp_temporary_failure",
    )

    assert updated.status == EmailOutboxStatus.PENDING
    assert updated.next_attempt_at == failure_time + timedelta(minutes=15)


def test_fourth_failure_marks_message_as_failed():
    message = create_message()
    current = message

    for _ in range(MAX_ATTEMPTS):
        current = current.claim(current.next_attempt_at)
        current = current.register_failure(
            current.next_attempt_at,
            "smtp_temporary_failure",
        )

    assert current.status == EmailOutboxStatus.FAILED
    assert current.attempts == MAX_ATTEMPTS
    assert current.claimed_at is None
    assert current.last_error_code == "smtp_temporary_failure"


def test_expired_claim_returns_message_to_pending():
    message = create_message()
    claimed = message.claim(message.created_at)
    recovery_time = message.created_at + PROCESSING_TIMEOUT

    updated = claimed.release_expired_claim(recovery_time)

    assert updated.status == EmailOutboxStatus.PENDING
    assert updated.attempts == 1
    assert updated.claimed_at is None
    assert updated.next_attempt_at == recovery_time
    assert updated.last_error_code == "processing_timeout"


def test_expired_claim_can_be_claimed_as_a_new_attempt():
    message = create_message()
    first_claim = message.claim(message.created_at)
    recovery_time = message.created_at + PROCESSING_TIMEOUT

    recovered = first_claim.release_expired_claim(recovery_time)
    second_claim = recovered.claim(recovery_time)

    assert second_claim.status == EmailOutboxStatus.PROCESSING
    assert second_claim.attempts == 2
    assert second_claim.claimed_at == recovery_time


def test_claim_is_not_released_before_timeout():
    message = create_message()
    claimed = message.claim(message.created_at)

    updated = claimed.release_expired_claim(
        message.created_at + PROCESSING_TIMEOUT - timedelta(seconds=1)
    )

    assert updated == claimed


def test_expired_claim_after_last_attempt_marks_message_as_failed():
    message = create_message()
    current = message

    for _ in range(MAX_ATTEMPTS - 1):
        current = current.claim(current.next_attempt_at)
        current = current.register_failure(
            current.next_attempt_at,
            "smtp_temporary_failure",
        )

    last_claim = current.claim(current.next_attempt_at)
    assert last_claim.claimed_at is not None

    recovery_time = last_claim.claimed_at + PROCESSING_TIMEOUT

    updated = last_claim.release_expired_claim(recovery_time)

    assert updated.status == EmailOutboxStatus.FAILED
    assert updated.attempts == MAX_ATTEMPTS
    assert updated.claimed_at is None
    assert updated.last_error_code == "processing_timeout"


def test_failure_does_not_change_terminal_message():
    message = create_message()
    claimed = message.claim(message.created_at)
    sent = claimed.mark_sent(message.created_at)

    assert (
        sent.register_failure(
            message.created_at,
            "smtp_temporary_failure",
        )
        == sent
    )


def test_release_expired_claim_does_not_change_non_processing_message():
    message = create_message()

    assert message.release_expired_claim(message.created_at) == message


def test_fail_permanently_marks_processing_message_as_failed():
    message = create_message()
    claimed = message.claim(message.created_at)

    failed = claimed.fail_permanently("invalid_email_payload")

    assert failed.status == EmailOutboxStatus.FAILED
    assert failed.attempts == 1
    assert failed.claimed_at is None
    assert failed.last_error_code == "invalid_email_payload"
    assert failed.next_attempt_at == claimed.next_attempt_at


def test_fail_permanently_does_not_change_non_processing_message():
    message = create_message()

    assert message.fail_permanently("invalid_email_payload") == message


def test_release_expired_claim_does_not_change_processing_message_without_claim_time():
    message = create_message()
    processing = EmailOutboxMessage(
        **{
            **message.__dict__,
            "status": EmailOutboxStatus.PROCESSING,
        }
    )

    assert processing.claimed_at is None
    assert processing.release_expired_claim(message.created_at) is processing


def test_mark_sent_is_rejected_when_processing_attempt_count_is_zero():
    message = create_message()
    processing = EmailOutboxMessage(
        **{
            **message.__dict__,
            "status": EmailOutboxStatus.PROCESSING,
        }
    )

    assert processing.attempts == 0
    assert processing.mark_sent(message.created_at) is processing


def test_mark_sent_clears_previous_delivery_error():
    message = create_message()
    first_claim = message.claim(message.created_at)
    failed = first_claim.register_failure(
        message.created_at,
        "smtp_temporary_failure",
    )
    second_claim = failed.claim(failed.next_attempt_at)

    sent = second_claim.mark_sent(second_claim.next_attempt_at)

    assert sent.status == EmailOutboxStatus.SENT
    assert sent.last_error_code is None


def test_fail_permanently_is_rejected_when_processing_attempt_count_is_zero():
    message = create_message()
    processing = EmailOutboxMessage(
        **{
            **message.__dict__,
            "status": EmailOutboxStatus.PROCESSING,
        }
    )

    assert processing.attempts == 0
    assert processing.fail_permanently("invalid_payload") is processing
