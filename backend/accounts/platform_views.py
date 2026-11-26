from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db.models import Count
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from campaigns.models import Campaign, Log, Suppression

from .models import Organization
from .plans import PLAN_ORDER, granted_caps, package_catalog
from .platform_ops import build_signals, mailbox_rows, pause_org_campaigns, pause_user_campaigns, record_event
from .serializers import UserSerializer

User = get_user_model()


class IsSuperAdmin(BasePermission):
    message = "Super Admin access is required."

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and getattr(request.user, "role", "") == "super_admin"
        )


def _admin_for(org):
    return org.members.filter(role="admin").order_by("id").first()


def _org_summary(org):
    admin = _admin_for(org)
    return {
        "id": org.id,
        "name": org.name,
        "website": org.website,
        "phone": org.phone,
        "country": org.country,
        "plan": org.plan,
        "requested_plan": org.requested_plan,
        "status": org.status,
        "onboarding_completed": org.onboarding_completed,
        "expected_monthly_volume": org.expected_monthly_volume,
        "member_count": org.member_count if hasattr(org, "member_count") else org.members.count(),
        "admin_email": admin.email if admin else "",
        "admin_name": (f"{admin.first_name} {admin.last_name}".strip() if admin else ""),
        "last_login": admin.last_login if admin else None,
        "created_at": org.created_at,
    }


def _quality(org):
    sent = Log.objects.filter(campaign__user__organization=org, status="success").count()
    failed = Log.objects.filter(campaign__user__organization=org, status="error").count()
    attempts = sent + failed
    recent = (
        Campaign.objects.filter(user__organization=org)
        .select_related("template")
        .order_by("-created_at")[:5]
    )
    return {
        "sent": sent,
        "failed": failed,
        "bounce_rate": round(failed / attempts * 100, 1) if attempts else 0,
        "unsubscribes": Suppression.objects.filter(
            user__organization=org, reason="unsubscribed", is_active=True
        ).count(),
        "paused_campaigns": Campaign.objects.filter(user__organization=org, status="paused").count(),
        "running_campaigns": Campaign.objects.filter(user__organization=org, status="running").count(),
        "recent_subjects": [
            {
                "campaign": item.name,
                "subject": (item.template.subject if item.template_id else "") or "",
                "status": item.status,
            }
            for item in recent
        ],
    }


class PlatformAccountListView(APIView):
    permission_classes = [IsAuthenticated, IsSuperAdmin]

    def get(self, request):
        orgs = list(Organization.objects.annotate(member_count=Count("members")).order_by("name", "id"))
        signals = {row["id"]: row for row in build_signals(orgs)}
        accounts = []
        for org in orgs:
            row = _org_summary(org)
            signal = signals.get(org.id, {})
            row.update({
                "sent_today": signal.get("sent_today", 0),
                "daily_cap": signal.get("daily_cap", 0),
                "alerts": signal.get("alerts", []),
                "admin_active": signal.get("admin_active", True),
            })
            accounts.append(row)
        accounts.sort(key=lambda row: (0 if row["alerts"] else 1, 0 if row["status"] == "pending" else 1, row["name"].lower()))
        return Response({"accounts": accounts})


class PlatformAccountDetailView(APIView):
    permission_classes = [IsAuthenticated, IsSuperAdmin]

    def get(self, request, org_id):
        org = Organization.objects.filter(pk=org_id).first()
        if not org:
            return Response({"error": "Account not found."}, status=status.HTTP_404_NOT_FOUND)
        members = [
            {
                "id": member.id,
                "email": member.email,
                "role": member.role,
                "name": f"{member.first_name} {member.last_name}".strip(),
                "is_active": member.is_active,
            }
            for member in org.members.order_by("role", "email")
        ]
        grants = granted_caps(org)
        signal = build_signals([org])[0]
        events = [
            {
                "id": event.id,
                "action": event.action,
                "summary": event.summary,
                "actor": event.actor.email if event.actor_id else "",
                "created_at": event.created_at,
            }
            for event in org.events.select_related("actor")[:40]
        ]
        return Response({
            "account": {
                **_org_summary(org),
                "address": org.address,
                "use_case": org.use_case,
                "notes": org.notes,
                "custom_limits": org.custom_limits or {},
                "weekly_scrape_used": org.weekly_scrape_used,
                "approved_at": org.approved_at,
                "sent_today": signal["sent_today"],
                "daily_cap": grants["daily_send_cap"],
                "weekly_cap": grants["weekly_scrape_cap"],
                "features": {
                    "mail": grants["mail"],
                    "scrape": grants["scrape"],
                    "ai": grants["ai"],
                    "team": grants["team"],
                },
                "alerts": signal["alerts"],
                "admin_active": signal["admin_active"],
            },
            "members": members,
            "quality": _quality(org),
            "mailboxes": mailbox_rows(org),
            "events": events,
        })


class PlatformAssignView(APIView):
    permission_classes = [IsAuthenticated, IsSuperAdmin]

    def post(self, request, org_id):
        org = Organization.objects.filter(pk=org_id).first()
        if not org:
            return Response({"error": "Account not found."}, status=status.HTTP_404_NOT_FOUND)

        previous_plan = org.plan
        previous_status = org.status
        plan = str(request.data.get("plan") or org.plan).strip().lower()
        new_status = str(request.data.get("status") or org.status).strip().lower()
        if plan not in PLAN_ORDER:
            return Response({"error": "Unknown package."}, status=status.HTTP_400_BAD_REQUEST)
        if new_status not in ("pending", "active", "suspended", "rejected"):
            return Response({"error": "Unknown status."}, status=status.HTTP_400_BAD_REQUEST)

        org.plan = plan
        org.status = new_status
        if "notes" in request.data:
            org.notes = str(request.data.get("notes") or "")
        limits = dict(org.custom_limits or {})
        previous_features = {key: limits.get(key) for key in ("mail", "scrape", "ai", "team", "daily_send_cap", "weekly_scrape_cap")}
        for key in ("mail", "scrape", "ai", "team"):
            if key in request.data:
                limits[key] = bool(request.data.get(key))
        for key in ("daily_send_cap", "weekly_scrape_cap"):
            if request.data.get(key) not in (None, ""):
                try:
                    limits[key] = max(0, int(request.data.get(key)))
                except (TypeError, ValueError):
                    return Response({"error": f"{key} must be a number."}, status=status.HTTP_400_BAD_REQUEST)
        org.custom_limits = limits
        if new_status == "active":
            org.approved_at = timezone.now()
            org.approved_by = request.user
            if not org.onboarding_completed:
                org.onboarding_completed = True
        org.save()

        if new_status in ("suspended", "rejected") and previous_status != new_status:
            pause_org_campaigns(org)
        if plan != previous_plan:
            record_event(org, request.user, "plan_changed", f"Changed package from {previous_plan} to {plan}.")
        if new_status != previous_status:
            if new_status == "active":
                record_event(org, request.user, "approved", f"Approved the account on the {plan} package.")
            elif new_status == "suspended":
                record_event(org, request.user, "suspended", "Suspended the account and paused running campaigns.")
            elif new_status == "rejected":
                record_event(org, request.user, "rejected", "Rejected the account and paused running campaigns.")
            else:
                record_event(org, request.user, "status_changed", f"Set status from {previous_status} to {new_status}.")
        current_features = {key: limits.get(key) for key in previous_features}
        if current_features != previous_features:
            enabled = [name for name in ("mail", "scrape", "ai", "team") if limits.get(name)]
            record_event(
                org,
                request.user,
                "features_changed",
                f"Set features to {', '.join(enabled) or 'none'}. Daily cap {limits.get('daily_send_cap', 0)}, weekly scrape {limits.get('weekly_scrape_cap', 0)}.",
            )

        return Response({"account": _org_summary(org), "quality": _quality(org)})


class PlatformMemberView(APIView):
    permission_classes = [IsAuthenticated, IsSuperAdmin]

    def post(self, request, org_id):
        org = Organization.objects.filter(pk=org_id).first()
        if not org:
            return Response({"error": "Account not found."}, status=status.HTTP_404_NOT_FOUND)
        if not granted_caps(org).get("team"):
            return Response(
                {"error": "Turn on team seats for this account before adding a member."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        email = str(request.data.get("email") or "").strip().lower()
        password = request.data.get("password") or ""
        if not email or "@" not in email:
            return Response({"error": "A valid email is required."}, status=status.HTTP_400_BAD_REQUEST)
        if User.objects.filter(email__iexact=email).exists():
            return Response({"error": "That email is already registered."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            validate_password(password)
        except ValidationError as exc:
            return Response({"error": " ".join(exc.messages)}, status=status.HTTP_400_BAD_REQUEST)

        first = str(request.data.get("first_name") or "").strip()
        last = str(request.data.get("last_name") or "").strip()
        username = email.split("@")[0]
        base = username
        suffix = 1
        while User.objects.filter(username=username).exists():
            suffix += 1
            username = f"{base}{suffix}"
        member = User.objects.create_user(
            email=email,
            username=username,
            password=password,
            first_name=first,
            last_name=last,
            role="member",
            organization=org,
        )
        return Response(UserSerializer(member).data, status=status.HTTP_201_CREATED)

    def delete(self, request, org_id, user_id):
        member = User.objects.filter(pk=user_id, organization_id=org_id, role="member").first()
        if not member:
            return Response({"error": "Member not found."}, status=status.HTTP_404_NOT_FOUND)
        member.is_active = False
        member.save(update_fields=["is_active"])
        return Response({"message": "Member deactivated."})


class PlatformQualityView(APIView):
    permission_classes = [IsAuthenticated, IsSuperAdmin]

    def get(self, request):
        rows = []
        for org in Organization.objects.order_by("name", "id"):
            rows.append({"id": org.id, "name": org.name or f"Organization {org.id}", "plan": org.plan, "status": org.status, **_quality(org)})
        return Response({"accounts": rows})


class PlatformHomeView(APIView):
    permission_classes = [IsAuthenticated, IsSuperAdmin]

    def get(self, request):
        orgs = list(Organization.objects.all())
        signals = build_signals(orgs)
        counts = {"pending": 0, "active": 0, "suspended": 0, "rejected": 0}
        for row in signals:
            if row["status"] in counts:
                counts[row["status"]] += 1
        alerts = [row for row in signals if row["alerts"]]
        alerts.sort(key=lambda row: (-len(row["alerts"]), row["name"].lower()))
        pending = [
            row for row in signals
            if row["status"] == "pending" and row["onboarding_completed"]
        ]
        volume = sorted(signals, key=lambda row: (-row["sent_today"], row["name"].lower()))
        return Response({
            "counts": counts,
            "alerts": alerts,
            "pending": pending,
            "volume": volume,
        })


class PlatformDecisionView(APIView):
    permission_classes = [IsAuthenticated, IsSuperAdmin]

    def post(self, request, org_id):
        org = Organization.objects.filter(pk=org_id).first()
        if not org:
            return Response({"error": "Account not found."}, status=status.HTTP_404_NOT_FOUND)
        action = str(request.data.get("action") or "").strip().lower()
        if org.status != "pending" or not org.onboarding_completed:
            return Response(
                {"error": "Only a finished onboarding request can be approved or rejected here."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if action == "approve":
            plan = org.requested_plan if org.requested_plan in PLAN_ORDER else org.plan
            org.plan = plan
            org.status = "active"
            org.approved_at = timezone.now()
            org.approved_by = request.user
            org.save()
            record_event(org, request.user, "approved", f"Approved the account on the {plan} package.")
        elif action == "reject":
            org.status = "rejected"
            org.save(update_fields=["status", "updated_at"])
            pause_org_campaigns(org)
            record_event(org, request.user, "rejected", "Rejected the account.")
        else:
            return Response({"error": "Choose approve or reject."}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"account": _org_summary(org)})


class PlatformAdminControlView(APIView):
    permission_classes = [IsAuthenticated, IsSuperAdmin]

    def post(self, request, org_id):
        org = Organization.objects.filter(pk=org_id).first()
        if not org:
            return Response({"error": "Account not found."}, status=status.HTTP_404_NOT_FOUND)
        admin = _admin_for(org)
        if not admin:
            return Response({"error": "This account has no admin login."}, status=status.HTTP_400_BAD_REQUEST)
        action = str(request.data.get("action") or "").strip().lower()
        if action == "reset_password":
            password = request.data.get("password") or ""
            try:
                validate_password(password, user=admin)
            except ValidationError as exc:
                return Response({"error": " ".join(exc.messages)}, status=status.HTTP_400_BAD_REQUEST)
            admin.set_password(password)
            admin.jwt_token_version = (admin.jwt_token_version or 1) + 1
            admin.save(update_fields=["password", "jwt_token_version"])
            record_event(org, request.user, "password_reset", f"Reset the password for {admin.email}.")
            return Response({"message": "Password updated. Existing sessions for that admin were signed out."})
        if action == "disable_login":
            admin.is_active = False
            admin.jwt_token_version = (admin.jwt_token_version or 1) + 1
            admin.save(update_fields=["is_active", "jwt_token_version"])
            pause_user_campaigns(admin)
            record_event(org, request.user, "login_disabled", f"Disabled login for {admin.email} and paused their campaigns.")
            return Response({"message": "Admin login disabled and their campaigns paused."})
        if action == "enable_login":
            admin.is_active = True
            admin.save(update_fields=["is_active"])
            record_event(org, request.user, "login_enabled", f"Enabled login for {admin.email}.")
            return Response({"message": "Admin login enabled."})
        return Response({"error": "Unknown admin action."}, status=status.HTTP_400_BAD_REQUEST)


class PlatformMailboxView(APIView):
    permission_classes = [IsAuthenticated, IsSuperAdmin]

    def get(self, request):
        return Response({"mailboxes": mailbox_rows()})


class PlatformPackageView(APIView):
    permission_classes = [IsAuthenticated, IsSuperAdmin]

    def get(self, request, key=None):
        catalog = package_catalog()
        if key:
            match = next((item for item in catalog if item["key"] == key), None)
            if match is None:
                return Response({"error": "Unknown package."}, status=status.HTTP_404_NOT_FOUND)
            return Response({"package": match})
        return Response({"packages": catalog})

    def put(self, request, key):
        from .models import PlanPackage

        if key not in PLAN_ORDER:
            return Response({"error": "Unknown package."}, status=status.HTTP_400_BAD_REQUEST)
        row = PlanPackage.objects.filter(key=key).first()
        if row is None:
            return Response({"error": "Package is not set up yet."}, status=status.HTTP_404_NOT_FOUND)
        name = str(request.data.get("name") or "").strip()
        if not name or len(name) > 40:
            return Response({"error": "Name is required and must be 40 characters or less."}, status=status.HTTP_400_BAD_REQUEST)
        price = str(request.data.get("price_label") or "").strip()
        summary = str(request.data.get("summary") or "").strip()
        if len(price) > 80 or len(summary) > 240:
            return Response({"error": "Price or summary is too long."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            daily = max(0, int(request.data.get("daily_send_cap")))
            weekly = max(0, int(request.data.get("weekly_scrape_cap")))
        except (TypeError, ValueError):
            return Response({"error": "Send and scrape caps must be numbers."}, status=status.HTTP_400_BAD_REQUEST)
        row.name = name
        row.price_label = price
        row.summary = summary
        row.mail = bool(request.data.get("mail"))
        row.scrape = bool(request.data.get("scrape"))
        row.ai = bool(request.data.get("ai"))
        row.team = bool(request.data.get("team"))
        row.daily_send_cap = daily
        row.weekly_scrape_cap = weekly
        row.save()
        return Response({"package": next(item for item in package_catalog() if item["key"] == key)})


class PlatformAIEngineView(APIView):
    permission_classes = [IsAuthenticated, IsSuperAdmin]

    def get(self, request):
        from campaigns.services.opencode_service import OpenCodeService
        from campaigns.views import AI_VARIANTS
        from .models import PlatformAISetting

        settings_obj = PlatformAISetting.get_settings()
        models_list = OpenCodeService.list_models()
        is_avail = OpenCodeService.is_available()

        return Response({
            "available": is_avail,
            "provider": "OpenCode",
            "active_model": settings_obj.model,
            "active_variant": settings_obj.variant,
            "temperature": settings_obj.temperature,
            "custom_instructions": settings_obj.custom_instructions,
            "models": models_list,
            "variants": AI_VARIANTS,
            "updated_at": settings_obj.updated_at,
        })

    def post(self, request):
        from .models import PlatformAISetting

        settings_obj = PlatformAISetting.get_settings()
        data = request.data
        if "model" in data:
            settings_obj.model = str(data["model"]).strip()
        if "variant" in data:
            settings_obj.variant = str(data["variant"]).strip()
        if "temperature" in data:
            try:
                settings_obj.temperature = max(0.0, min(1.0, float(data["temperature"])))
            except (ValueError, TypeError):
                pass
        if "custom_instructions" in data:
            settings_obj.custom_instructions = str(data["custom_instructions"]).strip()

        settings_obj.save()
        return Response({
            "message": "Platform AI settings saved successfully.",
            "active_model": settings_obj.model,
            "active_variant": settings_obj.variant,
            "temperature": settings_obj.temperature,
            "custom_instructions": settings_obj.custom_instructions,
        })


class PlatformAITestView(APIView):
    permission_classes = [IsAuthenticated, IsSuperAdmin]

    def post(self, request):
        from campaigns.services.opencode_service import OpenCodeService
        from .models import PlatformAISetting

        settings_obj = PlatformAISetting.get_settings()
        prompt = str(request.data.get("prompt") or "").strip()
        if not prompt:
            return Response({"error": "Prompt is required."}, status=status.HTTP_400_BAD_REQUEST)

        model = request.data.get("model") or settings_obj.model
        variant = request.data.get("variant") or settings_obj.variant
        instructions = request.data.get("custom_instructions") or settings_obj.custom_instructions

        output = OpenCodeService.generate_completion(
            prompt=prompt,
            model=model,
            variant=variant,
            system_instruction=instructions,
            timeout=60
        )

        last_error = OpenCodeService.get_last_error()
        fallback_msg = f"No output received from OpenCode. Details: {last_error}" if last_error else "No output received from OpenCode (check terminal/logs)."

        return Response({
            "model_used": model,
            "variant_used": variant,
            "output": output or fallback_msg,
        })
