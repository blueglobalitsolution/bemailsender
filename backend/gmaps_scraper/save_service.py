"""
Helpers to merge freshly scraped/enriched leads into a scrape session and
persist them into the user's Leads (campaigns.SavedCsv).

Key properties:
- Idempotent: a session is saved to exactly one SavedCsv row. Later syncs
  (e.g. after email enrichment) update that same row instead of creating
  duplicate lists.
- Merge-only: incoming leads update non-empty fields on the stored leads, so
  concurrent browser enrichment can never wipe emails collected earlier.
"""

import csv
import datetime
import io
import time

LEAD_COLUMNS = [
    "business_name",
    "email",
    "phone",
    "website",
    "full_address",
    "linkedin_url",
    "decision_maker_name",
]

# Fields that enrichment / the UI may fill in later. Only non-empty incoming
# values overwrite stored values.
MERGE_FIELDS = (
    "email",
    "all_emails",
    "emails",
    "is_enriched",
    "phone",
    "phones",
    "website",
    "domain",
    "fullAddress",
    "linkedin",
    "linkedin_url",
    "twitter",
    "twitter_url",
    "decision_maker_name",
    "decision_maker",
    "technologies",
    "summary",
)


def _lead_key(lead):
    if not isinstance(lead, dict):
        return ""
    return (lead.get("placeId") or (lead.get("name") or "").strip().lower()) or ""


def _is_empty(value):
    return value is None or value == "" or value == [] or value == {}


def _lead_name(lead):
    if not isinstance(lead, dict):
        return ""
    return (lead.get("name") or "").strip().lower()


def merge_leads(existing, incoming):
    """
    Merge two lead lists.

    Existing leads may be keyed by placeId while browser leads often only carry
    a name, so we keep a name index and match on name when placeId is missing
    (or unknown). This prevents duplicate rows when the UI syncs pure lead data.
    """
    merged = {}
    order = []
    name_index = {}

    for lead in existing or []:
        key = _lead_key(lead)
        if not key:
            continue
        if key not in merged:
            merged[key] = dict(lead)
            order.append(key)
        else:
            merged[key].update(lead)
        name = _lead_name(lead)
        if name:
            name_index.setdefault(name, key)

    for lead in incoming or []:
        name = _lead_name(lead)
        place = (lead.get("placeId") or "").strip() if isinstance(lead, dict) else ""
        key = place or name
        # If we know this business by name, update that row even when the
        # incoming payload has no placeId (or a different one).
        if name and name in name_index:
            key = name_index[name]
        if not key:
            continue
        if key not in merged:
            merged[key] = dict(lead)
            order.append(key)
            if name:
                name_index.setdefault(name, key)
            continue

        target = merged[key]
        for field in MERGE_FIELDS:
            value = lead.get(field)
            if not _is_empty(value):
                target[field] = value
        # Preserve any extra enriched fields we did not explicitly list.
        for field, value in lead.items():
            if field not in target and not _is_empty(value):
                target[field] = value

    return [merged[key] for key in order]


def merge_leads_into_session(session_id, incoming):
    """Merge incoming leads into the stored session row and persist it."""
    from .models import GmapsSession

    row = GmapsSession.objects.filter(session_id=session_id).first()
    if row is None:
        return None
    row.leads = merge_leads(row.leads or [], incoming or [])
    row.save(update_fields=["leads", "updated_at"])
    return row


def _lead_email(lead):
    email = (lead.get("email") or "").strip()
    if email:
        return email
    for key in ("all_emails", "emails"):
        values = lead.get(key)
        if isinstance(values, list):
            for value in values:
                if isinstance(value, str) and value.strip():
                    return value.strip()
    return ""


def _lead_phone(lead, full_address):
    phone = (lead.get("phone") or "").strip()
    if not phone and "Phone: " in full_address:
        try:
            phone = full_address.split("Phone: ")[1].split("|")[0].strip()
        except Exception:
            phone = ""
    return phone


def _clean_address(lead):
    address = (
        lead.get("fullAddress")
        or lead.get("about_text")
        or lead.get("description")
        or ""
    )
    address = str(address)
    if " | Phone:" in address:
        address = address.split(" | Phone:")[0].strip()
    return address.replace("\n", " ").strip()


def build_csv(leads):
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(LEAD_COLUMNS)
    for lead in leads:
        address = _clean_address(lead)
        writer.writerow(
            [
                lead.get("name", ""),
                _lead_email(lead),
                _lead_phone(lead, address),
                lead.get("website", ""),
                address,
                lead.get("linkedin_url", "") or lead.get("linkedin", ""),
                lead.get("decision_maker_name", "")
                or lead.get("decision_maker", "")
                or "",
            ]
        )
    return output.getvalue()


def save_session_to_leads(session_id, user, leads=None, name=None):
    """
    Save (or update) a scrape session's leads in the user's Leads list.

    Returns (saved_list, created). Returns (None, False) when there is nothing
    to save.
    """
    from .models import GmapsSession
    from campaigns.models import SavedCsv

    row = GmapsSession.objects.filter(session_id=session_id).first()
    if row is None:
        return None, False

    merged = merge_leads(row.leads or [], leads or [])
    if not merged:
        return None, False
    if merged != (row.leads or []):
        row.leads = merged
        row.save(update_fields=["leads", "updated_at"])

    content = build_csv(merged)

    from django.db import IntegrityError
    from django.utils import timezone as dj_timezone

    existing = None
    if row.saved_list_id and row.saved_list_id > 0:
        existing = SavedCsv.objects.filter(pk=row.saved_list_id, user=user).first()

    if existing is None:
        # Atomically claim the "saving" slot (0 = in progress) so two requests
        # finishing at the same time (e.g. auto-save + stop) cannot create
        # duplicate Leads lists.
        claimed = GmapsSession.objects.filter(
            pk=row.pk, saved_list_id__isnull=True
        ).update(saved_list_id=0, saved_at=dj_timezone.now())

        if not claimed:
            row.refresh_from_db()
            if row.saved_list_id == 0:
                stale = (
                    row.saved_at is None
                    or (dj_timezone.now() - row.saved_at).total_seconds() > 60
                )
                if stale:
                    GmapsSession.objects.filter(pk=row.pk, saved_list_id=0).update(
                        saved_at=dj_timezone.now()
                    )
                else:
                    # Another request is creating the list — wait for it.
                    for _ in range(25):
                        time.sleep(0.2)
                        row.refresh_from_db()
                        if row.saved_list_id and row.saved_list_id > 0:
                            existing = SavedCsv.objects.filter(
                                pk=row.saved_list_id, user=user
                            ).first()
                            break
                        if row.saved_list_id is None:
                            break

            row.refresh_from_db()
            if existing is None and row.saved_list_id and row.saved_list_id > 0:
                existing = SavedCsv.objects.filter(
                    pk=row.saved_list_id, user=user
                ).first()

    if existing is not None:
        existing.csv_content = content
        existing.columns = LEAD_COLUMNS
        existing.row_count = len(merged)
        existing.save(update_fields=["csv_content", "columns", "row_count"])
        return existing, False

    base_name = name or (
        f"{(row.query or '')[:60].strip() or 'Google Maps Leads'}"
        f" - {datetime.datetime.now().strftime('%b %d, %Y %H:%M')}"
    )
    final_name = base_name
    counter = 1
    saved = None
    for _ in range(25):
        try:
            saved = SavedCsv.objects.create(
                user=user,
                name=final_name,
                csv_content=content,
                columns=LEAD_COLUMNS,
                row_count=len(merged),
            )
            break
        except IntegrityError:
            # Another worker grabbed this name first; pick the next one.
            final_name = f"{base_name} ({counter})"
            counter += 1

    if saved is None:
        raise RuntimeError("Could not create Leads list (name collision).")

    row.saved_list_id = saved.pk
    row.saved_at = dj_timezone.now()
    row.save(update_fields=["saved_list_id", "saved_at", "updated_at"])
    return saved, True
