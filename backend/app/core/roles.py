import os


def _emails(variable: str) -> set[str]:
    """Emails listed in an environment variable (comma-separated). Read on every call so it is easy to test."""
    raw = os.getenv(variable, "")
    return {e.strip().lower() for e in raw.split(",") if e.strip()}


def moderator_emails() -> set[str]:
    return _emails("MODERATOR_EMAILS")


def admin_emails() -> set[str]:
    return _emails("ADMIN_EMAILS")


def is_moderator(email: str) -> bool:
    return email.strip().lower() in moderator_emails()


def is_admin(email: str) -> bool:
    return email.strip().lower() in admin_emails()


def is_listed(email: str) -> bool:
    """On either list in Render's settings. Those people cannot be demoted from the admin page: the list wins."""
    return is_admin(email) or is_moderator(email)


def _confirmed_enough(user) -> bool:
    from app.core.emailconfig import verification_required

    return not verification_required() or user.email_verified_at is not None


def has_admin_role(user) -> bool:
    """An admin is listed in ADMIN_EMAILS or has role 'admin', and (when verification is required) has a confirmed e-mail."""
    if not (is_admin(user.email) or getattr(user, "role", None) == "admin"):
        return False
    return _confirmed_enough(user)


def has_moderator_role(user) -> bool:
    """A moderator is listed in MODERATOR_EMAILS or has role 'moderator' (admins count too), with a confirmed e-mail when required."""
    if has_admin_role(user):
        return True
    if not (is_moderator(user.email) or getattr(user, "role", None) == "moderator"):
        return False
    return _confirmed_enough(user)


def role_name(user) -> str:
    """What the website is told: 'admin', 'moderator' or 'member'."""
    if has_admin_role(user):
        return "admin"
    if has_moderator_role(user):
        return "moderator"
    return "member"
