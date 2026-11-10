"""Plan capabilities. Enterprise numbers can be overridden on the organization."""

PLAN_ORDER = ("basic", "standard", "professional", "enterprise")

PLANS = {
    "basic": {
        "mail": True,
        "scrape": False,
        "ai": False,
        "team": False,
        "daily_send_cap": 100,
        "weekly_scrape_cap": 0,
    },
    "standard": {
        "mail": True,
        "scrape": True,
        "ai": False,
        "team": False,
        "daily_send_cap": 300,
        "weekly_scrape_cap": 200,
    },
    "professional": {
        "mail": True,
        "scrape": True,
        "ai": True,
        "team": False,
        "daily_send_cap": 1000,
        "weekly_scrape_cap": 2000,
    },
    "enterprise": {
        "mail": True,
        "scrape": True,
        "ai": True,
        "team": True,
        "daily_send_cap": 5000,
        "weekly_scrape_cap": 10000,
    },
}

EMPTY_CAPABILITIES = {
    "plan": None,
    "status": None,
    "mail": False,
    "scrape": False,
    "ai": False,
    "team": False,
    "daily_send_cap": 0,
    "weekly_scrape_cap": 0,
    "active": False,
}


def package_caps(key):
    """Saved package, or the built-in default when the row is missing."""
    from .models import PlanPackage

    row = PlanPackage.objects.filter(key=key).first()
    if row is None:
        return dict(PLANS.get(key, PLANS["basic"]))
    return row.as_caps()


def package_catalog():
    from .models import PlanPackage

    stored = {row.key: row for row in PlanPackage.objects.all()}
    catalog = []
    for key in PLAN_ORDER:
        row = stored.get(key)
        fallback = PLANS[key]
        catalog.append({
            "key": key,
            "name": row.name if row else key.title(),
            "price_label": row.price_label if row else "",
            "summary": row.summary if row else "",
            "mail": row.mail if row else fallback["mail"],
            "scrape": row.scrape if row else fallback["scrape"],
            "ai": row.ai if row else fallback["ai"],
            "team": row.team if row else fallback["team"],
            "daily_send_cap": row.daily_send_cap if row else fallback["daily_send_cap"],
            "weekly_scrape_cap": row.weekly_scrape_cap if row else fallback["weekly_scrape_cap"],
        })
    return catalog


def granted_caps(org):
    """Package defaults, then any features the Super Admin turned on for this account."""
    base = package_caps(org.plan if org.plan in PLANS else "basic")
    limits = org.custom_limits if isinstance(org.custom_limits, dict) else {}
    for key in ("mail", "scrape", "ai", "team"):
        if isinstance(limits.get(key), bool):
            base[key] = limits[key]
    for key in ("daily_send_cap", "weekly_scrape_cap"):
        if limits.get(key) not in (None, ""):
            try:
                base[key] = max(0, int(limits[key]))
            except (TypeError, ValueError):
                pass
    return base


def capabilities_for(org):
    if org is None:
        return dict(EMPTY_CAPABILITIES)
    base = granted_caps(org)
    base["plan"] = org.plan
    base["status"] = org.status
    base["active"] = org.status == "active" and org.onboarding_completed
    if org.status != "active" or not org.onboarding_completed:
        base["mail"] = False
        base["scrape"] = False
        base["ai"] = False
    return base
