"""
Django REST Framework API views for Google Maps Scraper and Enrichment Engine.
"""

import gzip
import json
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.permissions import AllowAny, IsAuthenticated

from accounts.tenant import FeaturePermission, TenantDenied, consume_scrape, scrape_remaining

from .enricher import run_enrichment_sync
from .parser import parse_gmaps_response
from .session_manager import create_session, get_session, stop_session


class GmapsStartSessionView(APIView):
    permission_classes = [IsAuthenticated, FeaturePermission]
    required_feature = "scrape"
    """
    POST /api/gmaps/start/
    Starts a new live scraping session.
    Payload: { "query": "Dentists in Mumbai", "targetCount": 50 }
    """

    def post(self, request):
        query = request.data.get("query", "").strip()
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
        session = create_session(query=query, target_count=target_count)
        consume_scrape(request.user, target_count)
        return Response(
            {
                "success": True,
                "sessionId": session.session_id,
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
    Payload:
      {
        "sessionId": "abc123",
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
                    leads_to_enrich = [l for l in sess.get_leads() if not l.get("is_enriched")]
                    if leads_to_enrich:
                        enriched_results = run_enrichment_sync(leads_to_enrich, concurrency=10)
                        for enl in enriched_results:
                            key = enl.get("placeId") or (enl.get("name") or "").lower()
                            if key in sess.leads_map:
                                sess.leads_map[key].update(enl)
                        if getattr(sess, "_persist", None):
                            sess._persist(sess)
                except Exception as e:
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
    """

    def get(self, request, session_id):
        session = get_session(session_id)
        if not session:
            return Response(
                {"success": False, "error": f"Session '{session_id}' not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        return Response(session.to_dict(), status=status.HTTP_200_OK)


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

        enriched = run_enrichment_sync(leads, concurrency=10)
        return Response({"success": True, "leads": enriched}, status=status.HTTP_200_OK)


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
