from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import InvalidToken
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken


class SessionAuthentication(JWTAuthentication):
    def get_user(self, validated_token):
        # Rotation and logout revoke only the access token paired with this refresh token.
        jti = validated_token.get("refresh_jti")
        if not jti or BlacklistedToken.objects.filter(token__jti=jti).exists():
            raise InvalidToken("登录已过期")
        return super().get_user(validated_token)
