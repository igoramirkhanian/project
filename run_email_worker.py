import logging

from dotenv import load_dotenv

from bootstrap_email_worker import create_send_pending_emails_use_case

logger = logging.getLogger(__name__)


def main() -> int:
    load_dotenv()

    try:
        use_case = create_send_pending_emails_use_case()
        processed = use_case.execute()
    except (RuntimeError, ValueError, OSError):
        logger.exception("Email worker execution failed")
        return 1

    print(f"Email worker processed {processed} message(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
