from django.urls import path
from .views import (
    GmapsStartSessionView,
    GmapsCollectView,
    GmapsStreamView,
    GmapsEnrichView,
    GmapsStopSessionView,
    GmapsMyLeadsView,
    GmapsCommandPostView,
    GmapsCommandPollView,
    GmapsSaveSessionLeadsView,
    GmapsSyncSessionView,
)

urlpatterns = [
    path("start/", GmapsStartSessionView.as_view(), name="gmaps-start-session"),
    path("collect/", GmapsCollectView.as_view(), name="gmaps-collect"),
    path("stream/<str:session_id>/", GmapsStreamView.as_view(), name="gmaps-stream"),
    path("enrich/", GmapsEnrichView.as_view(), name="gmaps-enrich"),
    path("stop/<str:session_id>/", GmapsStopSessionView.as_view(), name="gmaps-stop-session"),
    path("v1/sortleads/", GmapsMyLeadsView.as_view(), name="gmaps-my-leads"),
    path("command/", GmapsCommandPostView.as_view(), name="gmaps-command-post"),
    path("command/<str:session_id>/", GmapsCommandPollView.as_view(), name="gmaps-command-poll"),
    path("save-session/", GmapsSaveSessionLeadsView.as_view(), name="gmaps-save-session"),
    path("sync-session/", GmapsSyncSessionView.as_view(), name="gmaps-sync-session"),
]
