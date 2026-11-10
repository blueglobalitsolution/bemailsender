from django.core.signing import BadSignature, SignatureExpired, TimestampSigner
from urllib.parse import quote

_SIGNER = TimestampSigner(salt="reachengine-unsubscribe")
_MAX_AGE = 60 * 60 * 24 * 180


def make_unsubscribe_token(campaign_id, email: str) -> str:
    return _SIGNER.sign(f"{int(campaign_id)}:{email.strip().lower()}")


def unsubscribe_token_valid(token: str, campaign_id, email: str) -> bool:
    if not token:
        return False
    try:
        value = _SIGNER.unsign(token, max_age=_MAX_AGE)
    except (BadSignature, SignatureExpired):
        return False
    return value == f"{int(campaign_id)}:{email.strip().lower()}"


def unsubscribe_url(base_url: str, campaign_id, email: str) -> str:
    token = quote(make_unsubscribe_token(campaign_id, email), safe="")
    recipient = quote(email.strip(), safe="")
    return f"{base_url}/api/unsubscribe/{campaign_id}/{recipient}/?t={token}"
