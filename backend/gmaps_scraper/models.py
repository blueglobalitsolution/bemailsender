from django.conf import settings
from django.db import models


class GmapsSession(models.Model):
    session_id = models.CharField(max_length=16, unique=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="gmaps_sessions",
        null=True,
        blank=True,
    )
    organization = models.ForeignKey(
        "accounts.Organization",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="gmaps_sessions",
    )
    query = models.CharField(max_length=500, blank=True, default="")
    target_count = models.PositiveIntegerField(default=100)
    is_active = models.BooleanField(default=True)
    leads = models.JSONField(default=list, blank=True)
    seen_names = models.JSONField(default=list, blank=True)
    # Cross-worker fetch-more command channel (webapp -> extension).
    command_at = models.FloatField(null=True, blank=True)
    command_token = models.CharField(max_length=255, blank=True, default="")
    command_count = models.PositiveIntegerField(default=0)
    # Auto-save to Leads (campaigns.SavedCsv). Kept as an id so repeated
    # saves/updates always target the same list instead of duplicating it.
    saved_list_id = models.PositiveIntegerField(null=True, blank=True)
    saved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "gmaps_sessions"
        indexes = [
            models.Index(fields=["user", "-created_at"]),
            models.Index(fields=["organization", "-created_at"]),
        ]
