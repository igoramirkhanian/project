import smtplib
import ssl
from contextlib import suppress
from email.message import EmailMessage

from application.email_delivery_error import EmailDeliveryError

SMTP_TIMEOUT = 10


class SMTPConfigurationError(RuntimeError):
    """Ошибка конфигурации или авторизации SMTP."""


class SMTPPermanentDeliveryError(RuntimeError):
    """Постоянная ошибка доставки электронного письма."""


class SMTPEmailSender:
    """Отправляет электронные письма через SMTP."""

    def __init__(
        self,
        host: str,
        port: int,
        username: str,
        password: str,
        from_email: str,
        security: str,
    ) -> None:
        if not host.strip():
            raise ValueError("SMTP host must not be empty")

        if not 1 <= port <= 65535:
            raise ValueError("SMTP port must be between 1 and 65535")

        if not username.strip():
            raise ValueError("SMTP username must not be empty")

        if not password:
            raise ValueError("SMTP password must not be empty")

        if not from_email.strip():
            raise ValueError("SMTP sender address must not be empty")

        if security not in {"ssl", "starttls"}:
            raise ValueError("Unsupported SMTP security mode")

        self._host = host
        self._port = port
        self._username = username
        self._password = password
        self._from_email = from_email
        self._security = security

    def send(
        self,
        recipient: str,
        subject: str,
        body: str,
    ) -> None:
        message = EmailMessage()
        message["From"] = self._from_email
        message["To"] = recipient
        message["Subject"] = subject
        message.set_content(body)

        connection: smtplib.SMTP | None = None

        try:
            if self._security == "ssl":
                connection = smtplib.SMTP_SSL(
                    self._host,
                    self._port,
                    timeout=SMTP_TIMEOUT,
                    context=ssl.create_default_context(),
                )
            else:
                connection = smtplib.SMTP(
                    self._host,
                    self._port,
                    timeout=SMTP_TIMEOUT,
                )
                connection.starttls(context=ssl.create_default_context())

            connection.login(self._username, self._password)
            connection.send_message(message)

        except smtplib.SMTPAuthenticationError:
            raise SMTPConfigurationError("SMTP authentication failed") from None

        except smtplib.SMTPNotSupportedError:
            raise SMTPConfigurationError(
                "SMTP security mode is not supported"
            ) from None

        except smtplib.SMTPRecipientsRefused as error:
            response_codes = [response[0] for response in error.recipients.values()]

            if any(400 <= code < 500 for code in response_codes):
                raise EmailDeliveryError("Temporary SMTP recipient refusal") from None

            raise SMTPPermanentDeliveryError(
                "Permanent SMTP recipient refusal"
            ) from None

        except smtplib.SMTPResponseException as error:
            if 400 <= error.smtp_code < 500:
                raise EmailDeliveryError("Temporary SMTP server error") from None

            raise SMTPPermanentDeliveryError("Permanent SMTP server error") from None

        except smtplib.SMTPServerDisconnected:
            raise EmailDeliveryError("SMTP connection failed temporarily") from None

        except smtplib.SMTPException:
            raise SMTPPermanentDeliveryError("SMTP delivery failed") from None

        except (TimeoutError, OSError):
            raise EmailDeliveryError("SMTP connection failed temporarily") from None

        finally:
            if connection is not None:
                try:
                    connection.quit()
                except (OSError, smtplib.SMTPException, RuntimeError):
                    with suppress(OSError, smtplib.SMTPException, RuntimeError):
                        connection.close()
