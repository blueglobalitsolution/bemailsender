"""
Django REST Framework API views for Google Maps Scraper and Enrichment Engine.
"""

import gzip
from typing import Any, Dict
from django.core.signing import Signer, BadSignature
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.permissions import AllowAny, IsAuthenticated

from accounts.tenant import FeaturePermission, TenantDenied, consume_scrape, scrape_remaining

from .enricher import run_enrichment_sync
from .parser import parse_gmaps_response
from .save_service import merge_leads_into_session, save_session_to_leads
from .session_manager import (
    create_session,
    get_session,
    get_user_sessions,
    stop_session,
)

COLLECT_SIGNER = Signer(salt="gmaps_collect_token_salt")


def _ensure_session_row(session_id, user, leads=None):
    """
    Recreate a session row when the original was cleaned up but the browser is
    still holding leads/emails. This lets a late save succeed instead of 404.
    """
    from .models import GmapsSession

    if not session_id:
        return None
    row = GmapsSession.objects.filter(session_id=session_id).first()
    if row is not None:
        return row
    return GmapsSession.objects.create(
        session_id=session_id,
        user=user,
        query="",
        target_count=max(1, len(leads or [])),
        leads=[],
        is_active=False,
    )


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
    Payload: { "query": "Dentists in Mumbai", "targetCount": 100 }
    """

    def post(self, request):
        query = request.data.get("query", "").strip()

        # Only one active scrape session per user. Stopping older ones prevents
        # repeated "Find Leads" clicks from leaving zombie sessions behind.
        from gmaps_scraper.models import GmapsSession
        old_active = GmapsSession.objects.filter(user=request.user, is_active=True)
        for old in list(old_active):
            # Save the previous session to Leads before stopping it, otherwise
            # leads collected while the page was being switched are lost.
            try:
                save_session_to_leads(old.session_id, request.user)
            except Exception:
                pass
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
            requested = int(request.data.get("targetCount") or 100)
        except (TypeError, ValueError):
            requested = 50
        target_count = max(1, min(100, remaining, requested))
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
                    # Re-enrich leads that are marked enriched but still have no email —
                    # older runs marked is_enriched=True even when extraction failed.
                    leads_to_enrich = [
                        l for l in sess.get_leads()
                        if not l.get("is_enriched") or not l.get("email")
                    ]
                    if leads_to_enrich:
                        enriched_results = run_enrichment_sync(leads_to_enrich, concurrency=3)
                        if enriched_results:
                            # Merge into a *fresh* DB row instead of persisting this
                            # thread's stale snapshot — otherwise concurrent collects
                            # can wipe emails that another thread just found.
                            merge_leads_into_session(sess.session_id, enriched_results)

                    # If the session is complete (or was already saved), refresh the
                    # Leads list now that enrichment has run so it contains emails.
                    row = GmapsSession.objects.filter(session_id=sess.session_id).first()
                    if row is not None and (row.saved_list_id or not row.is_active):
                        from django.contrib.auth import get_user_model
                        user = get_user_model().objects.filter(pk=sess.user_id).first()
                        if user is not None:
                            save_session_to_leads(sess.session_id, user)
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
        session = get_session(session_id)
        if not session:
            return Response(
                {"success": False, "error": f"Session '{session_id}' not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        if getattr(session, "user_id", None) not in (None, request.user.pk):
            return Response(
                {"error": "You do not own this scrape session."},
                status=status.HTTP_403_FORBIDDEN,
            )

        session = stop_session(session_id)
        saved, _ = save_session_to_leads(session_id, request.user)

        return Response(
            {
                "success": True,
                "message": f"Session '{session_id}' stopped.",
                "totalCollected": len(session.leads_map),
                "savedListId": getattr(saved, "id", None),
                "savedListName": getattr(saved, "name", None),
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
        incoming = request.data.get("leads")
        session = get_session(session_id) if session_id else None
        if not session:
            # Session may have been cleaned up. If the browser still has leads,
            # recreate the row from them so emails are not lost.
            if not session_id or not isinstance(incoming, list) or not incoming:
                return Response({"error": "Session not found."}, status=status.HTTP_404_NOT_FOUND)
            _ensure_session_row(session_id, request.user, incoming)
            session = get_session(session_id)
            if not session:
                return Response({"error": "Session not found."}, status=status.HTTP_404_NOT_FOUND)
        if getattr(session, "user_id", None) not in (None, request.user.pk):
            return Response({"error": "You do not own this scrape session."}, status=status.HTTP_403_FORBIDDEN)

        # The browser has the freshest leads (including emails found by the UI
        # "Enrich" action). Merge them into the session before saving, otherwise
        # the CSV would be written from a stale server-side copy.
        if isinstance(incoming, list) and incoming:
            merge_leads_into_session(session_id, incoming)
            session = get_session(session_id) or session

        list_name = request.data.get("name") or None
        saved, created = save_session_to_leads(session_id, request.user, name=list_name)
        if saved is None:
            return Response({"error": "No leads to save."}, status=status.HTTP_400_BAD_REQUEST)

        return Response(
            {
                "success": True,
                "message": f"{'Saved' if created else 'Updated'} {saved.row_count} leads in Leads.",
                "name": saved.name,
                "savedListId": saved.id,
                "count": saved.row_count,
                "created": created,
            },
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class GmapsSyncSessionView(APIView):
    permission_classes = [IsAuthenticated, FeaturePermission]
    required_feature = "scrape"
    """
    POST /api/gmaps/sync-session/
    Pushes the browser's latest leads (e.g. after enrichment) into the session.
    If the session was already saved to Leads, that list is refreshed too.
    Payload: { "sessionId": "...", "leads": [...] }
    """

    def post(self, request):
        session_id = request.data.get("sessionId")
        incoming = request.data.get("leads")
        session = get_session(session_id) if session_id else None
        if not session:
            # Recreate an expired session so freshly enriched emails still land
            # in the Leads list instead of being dropped with a 404.
            if not session_id or not isinstance(incoming, list) or not incoming:
                return Response({"error": "Session not found."}, status=status.HTTP_404_NOT_FOUND)
            _ensure_session_row(session_id, request.user, incoming)
            session = get_session(session_id)
            if not session:
                return Response({"error": "Session not found."}, status=status.HTTP_404_NOT_FOUND)
        if getattr(session, "user_id", None) not in (None, request.user.pk):
            return Response({"error": "You do not own this scrape session."}, status=status.HTTP_403_FORBIDDEN)

        if not isinstance(incoming, list) or not incoming:
            return Response({"success": True, "count": 0, "saved": False}, status=status.HTTP_200_OK)

        row = merge_leads_into_session(session_id, incoming)
        saved = None
        created = False
        list_name = request.data.get("name") or None
        if row is not None and (row.saved_list_id or not row.is_active):
            # If this session was already saved (or is complete), refresh the list
            # now so newly found emails appear there immediately.
            saved, created = save_session_to_leads(session_id, request.user, name=list_name)

        return Response(
            {
                "success": True,
                "count": len(row.leads) if row is not None else len(incoming),
                "saved": saved is not None,
                "savedListId": getattr(saved, "id", None),
            },
            status=status.HTTP_200_OK,
        )
