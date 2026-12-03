"""
OTP generation, delivery, and verification.
"""
import hashlib
import secrets
import requests

from datetime import timedelta
from django.conf import settings
from django.utils import timezone
from django.contrib.auth.hashers import make_password

from .models import EmailOTP, PendingRegistration, User


OTP_TTL_MINUTES = getattr(settings, "OTP_TTL_MINUTES", 10)
OTP_MAX_ATTEMPTS = getattr(settings, "OTP_MAX_ATTEMPTS", 5)
OTP_RESEND_COOLDOWN_SECONDS = getattr(settings, "OTP_RESEND_COOLDOWN_SECONDS", 60)


class OTPError(Exception):
    """Raised for invalid, expired, exhausted, or rate-limited OTP requests."""


def _generate_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def _hash_code(code: str) -> str:
    return hashlib.sha256(
        f"{code}{settings.SECRET_KEY}".encode()
    ).hexdigest()


def _send_resend_email(recipient, subject, message):
    api_key = getattr(settings, "RESEND_API_KEY", "")

    if not api_key:
        raise RuntimeError("RESEND_API_KEY is not configured.")

    from_email = getattr(
        settings,
        "RESEND_FROM_EMAIL",
        "Unify <onboarding@resend.dev>"
    )

    response = requests.post(
        "https://api.resend.com/emails",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        json={
            "from": from_email,
            "to": [recipient],
            "subject": subject,
            "text": message,
        },
        timeout=20,
    )

    response.raise_for_status()


def _send_email(user, code: str, purpose: str) -> None:
    subject = {
        EmailOTP.Purpose.VERIFY_EMAIL: "Verify your email",
        EmailOTP.Purpose.PASSWORD_RESET: "Reset your password",
    }[purpose]

    message = (
        f"Your verification code is {code}\n\n"
        f"It expires in {OTP_TTL_MINUTES} minutes and can only be used once. "
        "If you didn't request this, you can safely ignore this email."
    )

    _send_resend_email(user.email, subject, message)


def request_otp(user, purpose: str) -> EmailOTP:
    cooldown_start = timezone.now() - timedelta(
        seconds=OTP_RESEND_COOLDOWN_SECONDS
    )

    recent = EmailOTP.objects.filter(
        user=user,
        purpose=purpose,
        created_at__gte=cooldown_start
    ).first()

    if recent:
        wait = OTP_RESEND_COOLDOWN_SECONDS - int(
            (timezone.now() - recent.created_at).total_seconds()
        )
        raise OTPError(
            f"Please wait {max(wait, 1)}s before requesting another code."
        )

    EmailOTP.objects.filter(
        user=user,
        purpose=purpose,
        is_used=False
    ).update(is_used=True)

    code = _generate_code()

    otp = EmailOTP.objects.create(
        user=user,
        purpose=purpose,
        code_hash=_hash_code(code),
        expires_at=timezone.now() + timedelta(minutes=OTP_TTL_MINUTES),
    )

    _send_email(user, code, purpose)

    return otp


def verify_otp(user, code: str, purpose: str) -> EmailOTP:
    otp = EmailOTP.objects.filter(
        user=user,
        purpose=purpose,
        is_used=False
    ).first()

    if not otp:
        raise OTPError("No active code for this request. Ask for a new one.")

    if otp.is_expired():
        raise OTPError("This code has expired. Ask for a new one.")

    if otp.attempts >= OTP_MAX_ATTEMPTS:
        raise OTPError("Too many incorrect attempts. Ask for a new one.")

    if _hash_code(code) != otp.code_hash:
        otp.attempts += 1
        otp.save(update_fields=["attempts"])
        raise OTPError("Incorrect code.")

    otp.is_used = True
    otp.save(update_fields=["is_used"])

    return otp


def request_registration_otp(
    pending: PendingRegistration,
    first_name: str,
    last_name: str,
    password: str
) -> None:

    cooldown_start = timezone.now() - timedelta(
        seconds=OTP_RESEND_COOLDOWN_SECONDS
    )

    if (
        pending.pk
        and pending.code_hash != "pending"
        and pending.created_at >= cooldown_start
        and not pending.is_used
    ):
        wait = OTP_RESEND_COOLDOWN_SECONDS - int(
            (timezone.now() - pending.created_at).total_seconds()
        )
        raise OTPError(
            f"Please wait {max(wait, 1)}s before requesting another code."
        )

    code = _generate_code()

    pending.first_name = first_name
    pending.last_name = last_name
    pending.password_hash = make_password(password)
    pending.code_hash = _hash_code(code)
    pending.created_at = timezone.now()
    pending.expires_at = timezone.now() + timedelta(
        minutes=OTP_TTL_MINUTES
    )
    pending.attempts = 0
    pending.is_used = False
    pending.save()

    message = (
        f"Your Unify registration verification code is {code}\n\n"
        f"It expires in {OTP_TTL_MINUTES} minutes and can only be used once. "
        "If you didn't request this, you can safely ignore this email."
    )

    _send_resend_email(
        pending.email,
        "Verify your Unify account",
        message
    )


def verify_registration_otp(
    pending: PendingRegistration,
    code: str
) -> User:

    if pending.is_used:
        raise OTPError(
            "This code has already been used. Please register again."
        )

    if pending.is_expired():
        raise OTPError(
            "This code has expired. Please register again to get a new code."
        )

    if pending.attempts >= OTP_MAX_ATTEMPTS:
        raise OTPError(
            "Too many incorrect attempts. Please register again to get a new code."
        )

    if _hash_code(code) != pending.code_hash:
        pending.attempts += 1
        pending.save(update_fields=["attempts"])
        raise OTPError("Incorrect code.")

    if User.objects.filter(email__iexact=pending.email).exists():
        raise OTPError(
            "An account with this email already exists. Please log in."
        )

    user = User(
        email=pending.email,
        first_name=pending.first_name,
        last_name=pending.last_name,
        is_verified=True,
    )

    user.password = pending.password_hash
    user.save()

    pending.is_used = True
    pending.save(update_fields=["is_used"])
    pending.delete()

    return user