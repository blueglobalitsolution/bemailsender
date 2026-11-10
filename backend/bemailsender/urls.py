from django.contrib import admin
from django.urls import path, include

from django.conf import settings
from django.conf.urls.static import static

from accounts.views import PlanCatalogView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/plans/", PlanCatalogView.as_view(), name="plan-catalog"),
    path("api/auth/", include("accounts.urls")),
    path("api/platform/", include("accounts.platform_urls")),
    path("api/gmaps/", include("gmaps_scraper.urls")),
    path("api/", include("campaigns.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
