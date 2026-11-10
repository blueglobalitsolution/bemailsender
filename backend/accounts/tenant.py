"""Organization scope, plan gates, and scrape/send quotas."""

import datetime

from django.utils import timezone
from rest_framework.permissions import BasePermission

from .plans import capabilities_for


class TenantDenied(Exception):
    def __init__(self, message, status_code=403):
        super().__init__(message)
        self.status_code = status_code


def tenant_kwargs(user, prefix="user"):
    """Filter kwargs so Enterprise members share their organization's rows."""
    org_id = getattr(user, "organization_id", None)
    if org_id:
        return {f"{prefix}__organization_id": org_id}
    return {prefix: user}


def assert_feature(user, feature):
    if not user or not user.is_authenticated:
        raise TenantDenied("Authentication required.", 401)
    if getattr(user, "role", "") == "super_admin":
        raise TenantDenied("Super Admin accounts do not send mail or use customer tools.")
    org = getattr(user, "organization", None)
    if org is None:
        raise TenantDenied("This account is not attached to an organization.")
    if not org.onboarding_completed:
        raise TenantDenied("Finish onboarding before using the product.")
    if org.status == "suspended":
        raise TenantDenied("This organization is suspended.")
    if org.status != "active":
        raise TenantDenied("This organization is waiting for plan approval.")
    caps = capabilities_for(org)
    if not caps.get(feature):
        raise TenantDenied("This action is not included in your current plan.")
    return caps


def mail_block_reason(user):
    """Return a short code when this user must not send, or None."""
    if getattr(user, "role", "") == "super_admin" or not getattr(user, "organization_id", None):
        return "inactive"
    org = user.organization
    if org.status == "suspended":
        return "suspended"
    if org.status != "active" or not org.onboarding_completed:
        return "inactive"
    caps = capabilities_for(org)
    if not caps.get("mail"):
        return "plan"
    if sends_today(org) >= caps["daily_send_cap"]:
        return "cap"
    return None


def sends_today(org):
    from campaigns.models import RecipientSend

    start = timezone.now().replace(hour=0, minute=0, second=0, microsecond=0)
    return RecipientSend.objects.filter(
        user__organization=org, sent_at__gte=start
    ).count()


def _week_start(day):
    return day - datetime.timedelta(days=day.weekday())


def reset_scrape_week(org):
    today = timezone.localdate()
    start = _week_start(today)
    if org.scrape_week_start != start:
        org.weekly_scrape_used = 0
        org.scrape_week_start = start
        org.save(update_fields=["weekly_scrape_used", "scrape_week_start"])
    return org


def scrape_remaining(user):
    caps = assert_feature(user, "scrape")
    org = reset_scrape_week(user.organization)
    return max(0, caps["weekly_scrape_cap"] - org.weekly_scrape_used)


def consume_scrape(user, count):
    if count <= 0:
        return 0
    org = reset_scrape_week(user.organization)
    org.weekly_scrape_used = org.weekly_scrape_used + int(count)
    org.save(update_fields=["weekly_scrape_used", "scrape_week_start"])
    return int(count)


class FeaturePermission(BasePermission):
    message = "This action is not included in your current plan."

    def has_permission(self, request, view):
        feature = getattr(view, "required_feature", "mail")
        try:
            assert_feature(request.user, feature)
            return True
        except TenantDenied as exc:
            self.message = str(exc)
            return False


def guard(feature):
    """Innermost view decorator. Runs after DRF authentication."""
    from rest_framework.response import Response

    def deco(fn):
        def wrapper(request, *args, **kwargs):
            try:
                assert_feature(request.user, feature)
            except TenantDenied as exc:
                return Response({"error": str(exc)}, status=exc.status_code)
            return fn(request, *args, **kwargs)

        wrapper.__name__ = getattr(fn, "__name__", "guarded")
        wrapper.__doc__ = getattr(fn, "__doc__", None)
        return wrapper

    return deco
