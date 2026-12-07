#Owns Transactions, invariants, orderinng of side effects.
import hashlib

import secrets
from datetime import timedelta

from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone
from universities.models import EmailDomain, University
from .models import EmailToken, User


class UnkownEmailDomain(ValueError):
    """Raised when no active university claims the user's email domain """
    
@transaction.atomic()
def register_user(*, email:str, full_name: str, password: str) -> User:
    """ 
    Takes requesting user's information(email, full_name and password) and builds the user object.
    Checks email domain and verifies that the university is active.
    Input:
        email
        full_name
        password
    Returns:
        User
    """
    normalized_email = User.objects.normalize_email(email).strip().lower()
    domain_part = normalized_email.rsplit("@", 1)[-1]

    email_domain = (
        EmailDomain.objects.select_related("university").filter(
            domain__iexact=domain_part,
            is_active=True,
            university__status=University.Status.ACTIVE,
        ).first()
    )
    if email_domain is None:
        raise UnkownEmailDomain("This email domain is not registered with an active university.")

    user = User.objects.create_user(
        email=normalized_email,
        password=password,
        full_name=full_name,
        university=email_domain.university,
        status=User.Status.PENDING,
    )
    return user

@transaction.atomic()
def generate_email_token(user):
    """ 
    Generates raw toke to be used during email verification
    returns:
        raw_token - Passed to send_verification_email to be sent to requesting user's email.
                  - Used by verify_email_token to verify the token.
    """
    raw_token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    EmailToken.objects.create(
        user=user,
        university=user.university,
        purpose=EmailToken.Purpose.VERIFY_EMAIL,
        token_hash=token_hash,
        expires_at=timezone.now() + timedelta(hours=24),
    )
    return raw_token


def send_verification_email(user, raw_token):
    send_mail(
        "EMAIL VERIFICATION",
        f"Welcome {user.full_name}. We are happy to have you on our platform Thank you for choosing to join our platform. \n To complete your registration and get started, please verify your email address by clicking on the link below: \n \n {raw_token}. \n",
        "ngigemwaniki2004@gmail.com",
        [user.email],     
    )


class EmailVerificationError(ValueError):
    """Raised when email verification fails due to invalid or expired token."""

#wrap in tenant_scope(user.university_id) since RLS is on for accounts_user table.
@transaction.atomic()
def verify_email_token(*, raw_token: str) -> User:
    """Consume a verify_email token and activate the account it belongs to.

    The caller passes the RAW token exactly as it was emailed.  It is hashed
    here before lookup because only the SHA-256 digest is ever stored.

    Behaviour
    ---------
    * unknown token            -> EmailVerificationError
    * already-consumed token   -> EmailVerificationError
    * expired token            -> EmailVerificationError
    * account already active   -> token consumed, user returned (idempotent)
    * account pending          -> token consumed, status becomes active
    * any other status         -> EmailVerificationError

    Raises
    ------
    EmailVerificationError
        When the token is unusable or the account cannot be activated.
    """
    digest = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    now = timezone.now()

    token = (EmailToken.objects.select_for_update().filter(token_hash=digest, purpose=EmailToken.Purpose.VERIFY_EMAIL).first())
    if token is None:
        raise EmailVerificationError("The provided email verification token is invalid.")
    if token.consumed_at is not None:
        raise EmailVerificationError("The provided email verification token has been used.")
    if token.expires_at <= now:
        raise EmailVerificationError("The provided email verification token has expired.")

    user = User.objects.select_for_update().get(pk=token.user_id)

    # Already verified: burn the token so it cannot be replayed, then stop.
    if user.status == User.Status.ACTIVE:
        token.consumed_at = now
        token.save(update_fields=["consumed_at"])
        return user

    if user.status != User.Status.PENDING:
        raise EmailVerificationError("This account cannot be verified in its current state.")
    if user.university_id is None:
        raise EmailVerificationError("This account has no university assigned.")
    if token.university_id and token.university_id != user.university_id:
        raise EmailVerificationError("Token and account belong to different universities.")

    token.consumed_at = now
    token.save(update_fields=["consumed_at"])

    user.status = User.Status.ACTIVE
    user.email_verified_at = now
    user.save(update_fields=["status", "email_verified_at"])
    return user