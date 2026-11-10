"""Super Admin oversight: alerts, today's volume, mailboxes, and audit notes."""

import datetime

from django.db.models import Count
from django.db.models.functions import TruncDate
from django.utils import timezone

from campaigns.models import Campaign, Identity, Log, RecipientSend, Suppression

from .models import OrganizationEvent
from .plans import granted_caps

BREVO_HOSTS = {"api.brevo.com", "brevo", "brevo_api"}
BOUNCE_MIN_ATTEMPTS = 20
UNSUB_MIN_SENT = 50
UNSUB_RATE = 2.0
CAP_WINDOW_DAYS = 14
CAP_HIT_DAYS = 2


def record_event(org, actor, action, summary):
    OrganizationEvent.objects.create(
        organization=org,
        actor=actor if getattr(actor, "is_authenticated", False) else None,
        action=action,
        summary=summary[:255],
    )


def pause_org_campaigns(org):
    return Campaign.objects.filter(
        user__organization=org, status__in=["running", "scheduled"]
    ).update(status="paused")


def pause_user_campaigns(user):
    return Campaign.objects.filter(
        user=user, status__in=["running", "scheduled"]
    ).update(status="paused")


def display_daily_cap(org):
    return int(granted_caps(org)["daily_send_cap"])


def _cap_hit_days(org_ids):
    if not orgs_ready(org_ids):
        return {}
    start = timezone.now() - datetime.timedelta(days=CAP_WINDOW_DAYS)
    rows = (
        RecipientSend.objects.filter(user__organization_id__in=org_ids, sent_at__gte=start)
        .annotate(day=TruncDate("sent_at"))
        .values("user__organization_id", "day")
        .annotate(n=Count("id"))
    )
    counts = {}
    for row in rows:
        org_id = row["user__organization_id"]
        counts.setdefault(org_id, []).append(row["n"])
    return counts


def orgs_ready(org_ids):
    return bool(org_ids)


def build_signals(orgs):
    """Per-organization volume and misuse reasons. Inactive plans still show their cap."""
    org_ids = [org.id for org in orgs]
    sent_failed = {}
    if org_ids:
        for row in (
            Log.objects.filter(campaign__user__organization_id__in=org_ids, status__in=["success", "error"])
            .values("campaign__user__organization_id", "status")
            .annotate(n=Count("id"))
        ):
            bucket = sent_failed.setdefault(row["campaign__user__organization_id"], {"success": 0, "error": 0})
            bucket[row["status"]] = row["n"]
    unsubs = {}
    if org_ids:
        for row in (
            Suppression.objects.filter(
                user__organization_id__in=org_ids, reason="unsubscribed", is_active=True
            )
            .values("user__organization_id")
            .annotate(n=Count("id"))
        ):
            unsubs[row["user__organization_id"]] = row["n"]

    day_counts = _cap_hit_days(org_ids)
    today_start = timezone.now().replace(hour=0, minute=0, second=0, microsecond=0)
    sent_today = {}
    if org_ids:
        for row in (
            RecipientSend.objects.filter(user__organization_id__in=org_ids, sent_at__gte=today_start)
            .values("user__organization_id")
            .annotate(n=Count("id"))
        ):
            sent_today[row["user__organization_id"]] = row["n"]
    admins = {}
    if org_ids:
        from .models import User

        for admin in User.objects.filter(organization_id__in=org_ids, role="admin").order_by("id"):
            admins.setdefault(admin.organization_id, admin)

    rows = []
    for org in orgs:
        quality = sent_failed.get(org.id, {"success": 0, "error": 0})
        sent = quality["success"]
        failed = quality["error"]
        attempts = sent + failed
        bounce_rate = round(failed / attempts * 100, 1) if attempts else 0
        unsub_count = unsubs.get(org.id, 0)
        cap = display_daily_cap(org)
        today = sent_today.get(org.id, 0)
        admin = admins.get(org.id)
        threshold = float(admin.bounce_alert_threshold) if admin else 5.0
        reasons = []
        if attempts >= BOUNCE_MIN_ATTEMPTS and bounce_rate >= threshold:
            reasons.append(f"Bounce rate {bounce_rate}% is at or above {threshold:g}%")
        if sent >= UNSUB_MIN_SENT and sent and (unsub_count / sent * 100) >= UNSUB_RATE:
            reasons.append(f"Unsubscribe rate {unsub_count / sent * 100:.1f}%")
        hits = sum(1 for n in day_counts.get(org.id, []) if cap > 0 and n >= cap)
        if hits >= CAP_HIT_DAYS:
            reasons.append(f"Daily cap hit on {hits} days in the last {CAP_WINDOW_DAYS} days")
        rows.append({
            "id": org.id,
            "name": org.name or f"Organization {org.id}",
            "plan": org.plan,
            "requested_plan": org.requested_plan,
            "status": org.status,
            "onboarding_completed": org.onboarding_completed,
            "admin_email": admin.email if admin else "",
            "admin_active": bool(admin and admin.is_active),
            "sent_today": today,
            "daily_cap": cap,
            "bounce_rate": bounce_rate,
            "unsubscribes": unsub_count,
            "alerts": reasons,
        })
    return rows


def mailbox_rows(org=None):
    qs = Identity.objects.select_related("user", "user__organization").filter(user__organization__isnull=False)
    if org is not None:
        qs = qs.filter(user__organization=org)
    identities = list(qs.order_by("user__organization__name", "name"))
    ids = [item.id for item in identities]
    latest_error = {}
    if ids:
        since = timezone.now() - datetime.timedelta(days=14)
        logs = (
            Log.objects.filter(status="error", created_at__gte=since, campaign__identity_id__in=ids)
            .order_by("-created_at")
            .values("campaign__identity_id", "message", "created_at")
        )
        for log in logs:
            latest_error.setdefault(log["campaign__identity_id"], log)
    rows = []
    for item in identities:
        failure = latest_error.get(item.id)
        provider = "Brevo" if (item.host or "").lower() in BREVO_HOSTS else "SMTP"
        if failure:
            state = "failing"
        elif item.last_verified_at:
            state = "verified"
        else:
            state = "not_verified"
        message = ""
        if failure and failure.get("message"):
            message = str(failure["message"])[:180]
        rows.append({
            "id": item.id,
            "name": item.name,
            "provider": provider,
            "host": "" if provider == "Brevo" else item.host,
            "from_email": item.smtp_from_email or item.smtp_user,
            "organization_id": item.user.organization_id,
            "organization_name": item.user.organization.name or f"Organization {item.user.organization_id}",
            "state": state,
            "failure": message,
            "last_verified_at": item.last_verified_at,
            "last_failure_at": failure["created_at"] if failure else None,
            "daily_sent": item.daily_sent,
            "daily_limit": item.daily_limit,
        })
    return rows
