from django.apps import AppConfig


class GmapsScraperConfig(AppConfig):
    name = "gmaps_scraper"

    def ready(self):
        """Enable SQLite WAL mode on every new connection (web + worker threads)."""
        from django.db.backends.signals import connection_created

        def configure_sqlite(sender, connection, **kwargs):
            if connection.vendor != "sqlite":
                return
            try:
                with connection.cursor() as cursor:
                    cursor.execute("PRAGMA journal_mode=WAL")
                    cursor.execute("PRAGMA busy_timeout=30000")
                    cursor.execute("PRAGMA synchronous=NORMAL")
            except Exception:
                # Non-fatal: OPTIONS={"timeout": 30} still guards against lock errors.
                pass

        connection_created.connect(configure_sqlite, dispatch_uid="gmaps_sqlite_wal")
