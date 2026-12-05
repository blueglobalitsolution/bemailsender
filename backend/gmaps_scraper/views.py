"""
Django REST Framework API views for Google Maps Scraper and Enrichment Engine.
"""

import csv
import gzip
import io
import json
import datetime
from typing import Any, Dict
from django.core.signing import Signer, BadSignature
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.permissions import AllowAny, IsAuthenticated

from accounts.tenant import FeaturePermission, TenantDenied, consume_scrape, scrape_remaining

from .enricher import run_enrichment_sync
from .parser import parse_gmaps_response
from .session_manager import (
    create_session,
    get_session,
    get_user_sessions,
    stop_session,
)

COLLECT_SIGNER = Signer(salt="gmaps_collect_token_salt")


def generate_collect_token(session_id: str, user_id: int) -> str:
    """Generates a cryptographic signed token tying the session to the user."""
    return COLLECT_SIGNER.sign(f"{session_id}:{user_id}")


def verify_collect_token(token: str) -> tuple[str, int]:
    """Verifies the signed token and returns (session_id, user_id)."""
    try:
        original = COLLECT_SIGNER.unsign(token)
        parts = original.split(":", 1)
        if len(parts) == 2:
            return parts[0], int(parts[1])
    except (BadSignature, ValueError, TypeError):
        pass
    return "", 0


class GmapsStartSessionView(APIView):
    permission_classes = [IsAuthenticated, FeaturePermission]
    required_feature = "scrape"
    """
    POST /api/gmaps/start/
    Starts a new live scraping session scoped to the logged-in user.
    Payload: { "query": "Dentists in Mumbai", "targetCount": 50 }
    """

    def post(self, request):
        query = request.data.get("query", "").strip()

        # Only one active scrape session per user. Stopping older ones prevents
        # repeated "Find Leads" clicks from leaving zombie sessions behind.
        from gmaps_scraper.models import GmapsSession
        old_active = GmapsSession.objects.filter(user=request.user, is_active=True)
        for old in list(old_active):
            try:
                stop_session(old.session_id)
            except Exception:
                pass
        if old_active.exists():
            old_active.update(is_active=False)

        try:
            remaining = scrape_remaining(request.user)
        except TenantDenied as exc:
            return Response({"error": str(exc)}, status=exc.status_code)
        if remaining <= 0:
            return Response(
                {"error": "Weekly scrape limit for your plan is reached."},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )
        try:
            requested = int(request.data.get("targetCount") or 50)
        except (TypeError, ValueError):
            requested = 50
        target_count = max(1, min(50, remaining, requested))
        session = create_session(
            query=query,
            target_count=target_count,
            user=request.user,
            org=getattr(request.user, "organization", None),
        )
        consume_scrape(request.user, target_count)
        collect_token = generate_collect_token(session.session_id, request.user.pk)
        return Response(
            {
                "success": True,
                "sessionId": session.session_id,
                "collectToken": collect_token,
                "query": session.query,
                "targetCount": session.target_count,
            },
            status=status.HTTP_201_CREATED,
        )


class GmapsCollectView(APIView):
    permission_classes = [AllowAny]
    """
    POST /api/gmaps/collect/
    Receives Google Maps raw RPC data or parsed leads from the companion window / extension.
    Secured by active scrape sessionId and signed collectToken or matching session ownership.
    Payload:
      {
        "sessionId": "abc123",
        "collectToken": "...",
        "data": [...],        # raw Google Maps array or parsed leads
        "raw": ")]}'...",     # raw string
        "enrich": true        # whether to enrich immediately
      }
    """

    def post(self, request):
        session_id = request.data.get("sessionId")
        session = get_session(session_id) if session_id else None
        if not session or not session.is_active:
            return Response(
                {"error": "An active scrape session is required."},
                status=status.HTTP_403_FORBIDDEN,
            )

        token = request.data.get("collectToken") or request.headers.get("X-Collect-Token")
        if token:
            token_sid, token_uid = verify_collect_token(token)
            if token_sid != session.session_id or (getattr(session, "user_id", None) and session.user_id != token_uid):
                return Response(
                    {"error": "Invalid or expired collect token."},
                    status=status.HTTP_403_FORBIDDEN,
                )
        elif request.user and request.user.is_authenticated:
            if getattr(session, "user_id", None) not in (None, request.user.pk):
                return Response(
                    {"error": "You do not own this scrape session."},
                    status=status.HTTP_403_FORBIDDEN,
                )

        raw_payload = request.data.get("data") or request.data.get("raw")

        # 1. Parse payload if raw. Collect never fetches websites.
        parsed_leads = []
        if isinstance(raw_payload, list) and raw_payload and isinstance(raw_payload[0], dict) and "name" in raw_payload[0]:
            # Already parsed leads
            parsed_leads = raw_payload
        else:
            # Check if payload is gzipped bytes / array of numbers
            if isinstance(raw_payload, list) and raw_payload and isinstance(raw_payload[0], int):
                try:
                    decompressed = gzip.decompress(bytes(raw_payload)).decode("utf-8")
                    parsed_leads = parse_gmaps_response(decompressed)
                except Exception:
                    parsed_leads = parse_gmaps_response(raw_payload)
            else:
                parsed_leads = parse_gmaps_response(raw_payload)

        added_count = session.add_leads(parsed_leads)
        total_count = len(session.leads_map)
        is_active = session.is_active

        # Auto-enrich leads in background thread (extract emails, LinkedIn, decision maker names)
        if added_count > 0:
            def bg_enrich_task(sess):
                try:
                    from django.db import OperationalError
                    import time

                    # Re-enrich leads that are marked enriched but still have no email —
                    # older runs marked is_enriched=True even when extraction failed.
                    leads_to_enrich = [
                        l for l in sess.get_leads()
                        if not l.get("is_enriched") or not l.get("email")
                    ]
                    if leads_to_enrich:
                        enriched_results = run_enrichment_sync(leads_to_enrich, concurrency=3)
                        for enl in enriched_results:
                            key = enl.get("placeId") or (enl.get("name") or "").lower()
                            if key in sess.leads_map:
                                sess.leads_map[key].update(enl)
                        # SQLite can briefly lock while other workers write. Retry the
                        # final persist instead of silently dropping enriched data.
                        if getattr(sess, "_persist", None):
                            for attempt in range(5):
                                try:
                                    sess._persist(sess)
                                    break
                                except OperationalError:
                                    if attempt < 4:
                                        time.sleep(0.5 * (attempt + 1))
                except Exception:
                    pass

            import threading
            threading.Thread(target=bg_enrich_task, args=(session,), daemon=True).start()

        return Response(
            {
                "success": True,
                "added": added_count,
                "total": total_count,
                "isActive": is_active,
                "leads": parsed_leads,
            },
            status=status.HTTP_200_OK,
        )


class GmapsStreamView(APIView):
    permission_classes = [IsAuthenticated, FeaturePermission]
    required_feature = "scrape"
    """
    GET /api/gmaps/stream/<session_id>/
    Polls the real-time status of the current scraping session.
    Only the session owner may poll.
    """

    def get(self, request, session_id):
        session = get_session(session_id)
        if not session:
            return Response(
                {"success": False, "error": f"Session '{session_id}' not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        # Security: only the session owner may poll
        if getattr(session, "user_id", None) not in (None, request.user.pk):
            return Response(
                {"error": "You do not own this scrape session."},
                status=status.HTTP_403_FORBIDDEN,
            )

        return Response(session.to_dict(), status=status.HTTP_200_OK)


class GmapsMyLeadsView(APIView):
    permission_classes = [IsAuthenticated]
    """
    GET /api/v1/sortleads/
    Returns all scrape sessions and their leads for the logged-in user.
    Each user only sees their own sessions — never another user's data.
    """

    def get(self, request):
        sessions = get_user_sessions(request.user)
        data = []
        for s in sessions:
            data.append({
                "sessionId": s.session_id,
                "query": s.query,
                "targetCount": s.target_count,
                "count": len(s.leads_map),
                "isActive": s.is_active,
                "leads": list(s.leads_map.values()),
                "createdAt": s.created_at,
                "updatedAt": s.updated_at,
            })
        return Response({
            "success": True,
            "sessions": data,
            "total_sessions": len(data),
        }, status=status.HTTP_200_OK)


class GmapsEnrichView(APIView):
    permission_classes = [IsAuthenticated, FeaturePermission]
    required_feature = "ai"
    """
    POST /api/gmaps/enrich/
    Enriches a list of leads with emails & social media handles on demand.
    Payload: { "leads": [...] }
    """

    def post(self, request):
        leads = request.data.get("leads", [])
        if not leads:
            return Response({"success": True, "leads": []}, status=status.HTTP_200_OK)

        enriched = run_enrichment_sync(leads, concurrency=3)
        return Response({"success": True, "leads": enriched}, status=status.HTTP_200_OK)


# Fetch-more commands are stored on the GmapsSession row so all gunicorn
# workers share the same state (an in-memory dict was worker-local and broke).
import time as _time
from .models import GmapsSession
_COMMAND_GAP_SECONDS = 8


class GmapsCommandPostView(APIView):
    permission_classes = [IsAuthenticated, FeaturePermission]
    required_feature = "scrape"
    """
    POST /api/gmaps/command/
    Frontend asks the companion extension to load more leads for a session.
    Payload: { "sessionId": "...", "type": "fetch_more" }
    """

    def post(self, request):
        session_id = request.data.get("sessionId")
        session = get_session(session_id) if session_id else None
        if not session:
            return Response(
                {"error": "An active scrape session is required."},
                status=status.HTTP_403_FORBIDDEN,
            )
        if getattr(session, "user_id", None) not in (None, request.user.pk):
            return Response(
                {"error": "You do not own this scrape session."},
                status=status.HTTP_403_FORBIDDEN,
            )

        now = _time.time()
        row = GmapsSession.objects.filter(session_id=session_id).first()
        if row and row.command_at and now - row.command_at < _COMMAND_GAP_SECONDS:
            return Response(
                {"error": "Please wait a few seconds before requesting more leads."},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        token = generate_collect_token(session_id, request.user.pk)
        new_count = min((row.command_count if row else 0) + 1, 3)
        GmapsSession.objects.filter(session_id=session_id).update(
            command_at=now, command_token=token, command_count=new_count
        )
        return Response({"success": True, "command": "fetch_more", "queued": new_count}, status=status.HTTP_200_OK)


class GmapsCommandPollView(APIView):
    permission_classes = [AllowAny]
    """
    GET /api/gmaps/command/<session_id>/?token=<collectToken>
    The companion extension polls this. Returns a pending command once,
    then clears it so a single command triggers a single scroll.
    """

    def get(self, request, session_id):
        token = request.query_params.get("token", "")
        row = GmapsSession.objects.filter(session_id=session_id).first()
        if not row or not row.command_at:
            return Response({"command": None}, status=status.HTTP_200_OK)

        try:
            token_sid, token_uid = verify_collect_token(token)
        except Exception:
            token_sid, token_uid = None, None
        if token_sid != session_id:
            return Response({"error": "Invalid token."}, status=status.HTTP_403_FORBIDDEN)

        issued_at = row.command_at
        count = row.command_count or 1
        # Consume the command (shared across workers) and expire if older than 60s.
        GmapsSession.objects.filter(session_id=session_id).update(
            command_at=None, command_token="", command_count=0
        )
        if _time.time() - issued_at > 60:
            return Response({"command": None}, status=status.HTTP_200_OK)
        return Response({"command": "fetch_more", "count": count, "issuedAt": issued_at}, status=status.HTTP_200_OK)


class GmapsStopSessionView(APIView):
    permission_classes = [IsAuthenticated, FeaturePermission]
    required_feature = "scrape"
    """
    POST /api/gmaps/stop/<session_id>/
    Gracefully stops the active scraping session.
    """

    def post(self, request, session_id):
        session = stop_session(session_id)
        if not session:
            return Response(
                {"success": False, "error": f"Session '{session_id}' not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        return Response(
            {
                "success": True,
                "message": f"Session '{session_id}' stopped.",
                "totalCollected": len(session.leads_map),
            },
            status=status.HTTP_200_OK,
        )


class GmapsSaveSessionLeadsView(APIView):
    permission_classes = [IsAuthenticated, FeaturePermission]
    required_feature = "scrape"
    """
    POST /api/gmaps/save-session/
    Saves all leads from a scrape session directly into the user's Leads (SavedCsv).
    Payload: { "sessionId": "..." }  (no name needed — generated automatically)
    """

    def post(self, request):
        session_id = request.data.get("sessionId")
        session = get_session(session_id) if session_id else None
        if not session:
            return Response({"error": "Session not found."}, status=status.HTTP_404_NOT_FOUND)
        if getattr(session, "user_id", None) not in (None, request.user.pk):
            return Response({"error": "You do not own this scrape session."}, status=status.HTTP_403_FORBIDDEN)

        leads = list(session.leads_map.values())
        if not leads:
            return Response({"error": "No leads to save."}, status=status.HTTP_400_BAD_REQUEST)

        from campaigns.models import SavedCsv

        columns = [
            "business_name", "email", "phone", "website",
            "full_address", "linkedin_url", "decision_maker_name"
        ]
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(columns)
        for lead in leads:
            full_addr = lead.get("fullAddress", "") or lead.get("about_text", "") or lead.get("description", "")
            phone = lead.get("phone", "")
            if not phone and "Phone: " in full_addr:
                try:
                    phone = full_addr.split("Phone: ")[1].split("|")[0].strip()
                except Exception:
                    pass
            if " | Phone:" in full_addr:
                full_addr = full_addr.split(" | Phone:")[0].strip()
            writer.writerow([
                lead.get("name", ""), lead.get("email", ""), phone,
                lead.get("website", ""), str(full_addr).replace("\n", " "),
                lead.get("linkedin_url", "") or lead.get("linkedin", ""),
                lead.get("decision_maker_name", ""),
            ])

        name = f"{session.query[:60] or 'Google Maps Leads'} - {datetime.datetime.now().strftime('%b %d, %Y %H:%M')}"
        base_name, counter = name, 1
        while SavedCsv.objects.filter(user=request.user, name=name).exists():
            name = f"{base_name} ({counter})"
            counter += 1

        SavedCsv.objects.create(
            user=request.user,
            name=name,
            csv_content=output.getvalue(),
            columns=columns,
            row_count=len(leads),
        )
        return Response(
            {"success": True, "message": f"Saved {len(leads)} leads to Leads.", "name": name, "count": len(leads)},
            status=status.HTTP_201_CREATED,
        )
