from django.db import models


class GmapsSession(models.Model):
    session_id = models.CharField(max_length=16, unique=True)
    query = models.CharField(max_length=500, blank=True, default="")
    target_count = models.PositiveIntegerField(default=50)
    is_active = models.BooleanField(default=True)
    leads = models.JSONField(default=list, blank=True)
    seen_names = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "gmaps_sessions"
