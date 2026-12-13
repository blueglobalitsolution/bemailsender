"""
In-memory Session Manager for real-time live scraping synchronization.
Allows the companion popup / extension to push leads while the frontend streams them live.
"""

import time
import uuid
from typing import Any, Dict, List, Optional


class ScrapingSession:
    def __init__(
        self,
        session_id: str,
        query: str = "",
        target_count: int = 100,
        user_id: Optional[int] = None,
        org_id: Optional[int] = None,
    ):
        self.session_id = session_id
        self.query = query
        self.target_count = target_count
        self.user_id = user_id
        self.org_id = org_id
        self.created_at = time.time()
        self.updated_at = time.time()
        self.is_active = True
        self.leads_map: Dict[str, Dict[str, Any]] = {}  # keyed by placeId or clean name
        self.seen_names: set = set()

    def add_leads(self, new_leads: List[Dict[str, Any]]) -> int:
        """Adds new leads to the session, skipping duplicates, capped at target_count (max 100)."""
        added = 0
        for lead in new_leads:
            if len(self.leads_map) >= self.target_count:
                self.is_active = False
                break

            name = (lead.get("name") or "").strip()
            place_id = lead.get("placeId") or ""
            key = place_id if place_id else name.lower()

            if not key or key in self.leads_map or (name.lower() in self.seen_names):
                continue

            self.leads_map[key] = lead
            if name:
                self.seen_names.add(name.lower())
            added += 1

        self.updated_at = time.time()
        if len(self.leads_map) >= self.target_count:
            self.is_active = False
        if getattr(self, "_persist", None):
            self._persist(self)

        return added

    def get_leads(self) -> List[Dict[str, Any]]:
        return list(self.leads_map.values())

    def to_dict(self) -> Dict[str, Any]:
        return {
            "sessionId": self.session_id,
            "query": self.query,
            "targetCount": self.target_count,
            "count": len(self.leads_map),
            "isActive": self.is_active,
            "leads": self.get_leads(),
            "updatedAt": self.updated_at,
        }


def _db_model():
    try:
        from django.apps import apps
        if not apps.ready:
            return None
        from .models import GmapsSession
        return GmapsSession
    except Exception:
        return None


def _from_row(row) -> ScrapingSession:
    session = ScrapingSession(
        row.session_id,
        query=row.query,
        target_count=row.target_count,
        user_id=row.user_id,
        org_id=row.organization_id,
    )
    session.created_at = row.created_at.timestamp()
    session.updated_at = row.updated_at.timestamp()
    session.is_active = row.is_active
    session.leads_map = {}
    session.seen_names = set(row.seen_names or [])
    for lead in row.leads or []:
        name = (lead.get("name") or "").strip()
        place_id = lead.get("placeId") or ""
        key = place_id if place_id else name.lower()
        if key:
            session.leads_map[key] = lead
    session._row_id = row.pk

    def persist(current: ScrapingSession):
        Model = _db_model()
        if Model is None:
            return
        from django.utils import timezone as dj_timezone
        # SQLite: a single UPDATE statement is atomic on its own. Avoid
        # select_for_update()/atomic() here — they hold a write lock for the
        # whole transaction and cause "database is locked" under concurrency.
        Model.objects.filter(pk=current._row_id).update(
            leads=list(current.leads_map.values()),
            seen_names=list(current.seen_names),
            is_active=current.is_active,
            updated_at=dj_timezone.now(),
        )

    session._persist = persist
    return session


class SessionManager:
    _sessions: Dict[str, ScrapingSession] = {}

    @classmethod
    def create_session(
        cls,
        query: str = "",
        target_count: int = 100,
        user=None,
        org=None,
    ) -> ScrapingSession:
        session_id = str(uuid.uuid4())[:8]
        user_id = getattr(user, "pk", None) if user else None
        org_id = getattr(org, "pk", None) if org else None
        Model = _db_model()
        if Model is not None:
            cls._cleanup_old_sessions()
            row = Model.objects.create(
                session_id=session_id,
                query=query[:500],
                target_count=target_count,
                leads=[],
                seen_names=[],
                is_active=True,
                user_id=user_id,
                organization_id=org_id,
            )
            return _from_row(row)
        session = ScrapingSession(
            session_id,
            query=query,
            target_count=target_count,
            user_id=user_id,
            org_id=org_id,
        )
        cls._sessions[session_id] = session
        cls._cleanup_old_sessions()
        return session

    @classmethod
    def get_session(cls, session_id: str) -> Optional[ScrapingSession]:
        Model = _db_model()
        if Model is not None:
            row = Model.objects.filter(session_id=session_id).first()
            if row is None:
                return None
            if time.time() - row.created_at.timestamp() > 604800:
                row.delete()
                return None
            return _from_row(row)
        return cls._sessions.get(session_id)

    @classmethod
    def get_user_sessions(cls, user) -> list:
        """Return all sessions for a user (most recent first)."""
        Model = _db_model()
        if Model is not None:
            qs = Model.objects.filter(user=user).order_by("-created_at")
            return [_from_row(r) for r in qs]
        return [s for s in cls._sessions.values() if getattr(s, "user_id", None) == user.pk]

    @classmethod
    def stop_session(cls, session_id: str) -> Optional[ScrapingSession]:
        session = cls.get_session(session_id)
        if session:
            session.is_active = False
            session.updated_at = time.time()
            if getattr(session, "_persist", None):
                session._persist(session)
        return session

    @classmethod
    def _cleanup_old_sessions(cls):
        """Removes sessions older than 7 days (keeps leads available for late saves)."""
        Model = _db_model()
        if Model is not None:
            from datetime import timedelta
            from django.utils import timezone as dj_timezone
            Model.objects.filter(created_at__lt=dj_timezone.now() - timedelta(days=7)).delete()
            return
        now = time.time()
        expired = [sid for sid, s in cls._sessions.items() if now - s.created_at > 604800]
        for sid in expired:
            del cls._sessions[sid]


# Singleton instance helpers
create_session = SessionManager.create_session
get_session = SessionManager.get_session
get_user_sessions = SessionManager.get_user_sessions
stop_session = SessionManager.stop_session
