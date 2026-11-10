from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import AuthenticationFailed


class VersionedJWTAuthentication(JWTAuthentication):
    """Reject tokens issued before a password reset or a forced sign-out."""

    def get_user(self, validated_token):
        user = super().get_user(validated_token)
        version = int(getattr(user, "jwt_token_version", 1) or 1)
        token_version = validated_token.get("tv")
        if token_version is None:
            if version > 1:
                raise AuthenticationFailed("Session expired.", code="session_expired")
            return user
        if int(token_version) != version:
            raise AuthenticationFailed("Session expired.", code="session_expired")
        return user
