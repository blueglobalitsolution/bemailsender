from rest_framework_simplejwt.tokens import RefreshToken


def issue_refresh(user):
    refresh = RefreshToken.for_user(user)
    refresh["tv"] = int(user.jwt_token_version or 1)
    return refresh
