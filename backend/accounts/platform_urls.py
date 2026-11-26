from django.urls import path

from .platform_views import (
    PlatformAccountDetailView,
    PlatformAccountListView,
    PlatformAdminControlView,
    PlatformAssignView,
    PlatformDecisionView,
    PlatformHomeView,
    PlatformMailboxView,
    PlatformMemberView,
    PlatformPackageView,
    PlatformQualityView,
    PlatformAIEngineView,
    PlatformAITestView,
)

urlpatterns = [
    path("home/", PlatformHomeView.as_view(), name="platform-home"),
    path("ai/", PlatformAIEngineView.as_view(), name="platform-ai"),
    path("ai/test/", PlatformAITestView.as_view(), name="platform-ai-test"),
    path("packages/", PlatformPackageView.as_view(), name="platform-packages"),
    path("packages/<str:key>/", PlatformPackageView.as_view(), name="platform-package"),
    path("mailboxes/", PlatformMailboxView.as_view(), name="platform-mailboxes"),
    path("accounts/", PlatformAccountListView.as_view(), name="platform-accounts"),
    path("accounts/<int:org_id>/", PlatformAccountDetailView.as_view(), name="platform-account"),
    path("accounts/<int:org_id>/assign/", PlatformAssignView.as_view(), name="platform-assign"),
    path("accounts/<int:org_id>/decision/", PlatformDecisionView.as_view(), name="platform-decision"),
    path("accounts/<int:org_id>/admin/", PlatformAdminControlView.as_view(), name="platform-admin-control"),
    path("accounts/<int:org_id>/members/", PlatformMemberView.as_view(), name="platform-members"),
    path("accounts/<int:org_id>/members/<int:user_id>/", PlatformMemberView.as_view(), name="platform-member"),
    path("quality/", PlatformQualityView.as_view(), name="platform-quality"),
]
