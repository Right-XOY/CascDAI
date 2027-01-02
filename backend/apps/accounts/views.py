from common.api import Problem, digest
from common.views import ADMIN, ALL, Browse, Input, StrictFields, checked, expected
from django.contrib.auth.models import User
from django.core.cache import cache
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.response import Response
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.serializers import (
    TokenBlacklistSerializer,
    TokenObtainPairSerializer,
    TokenRefreshSerializer,
)
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.utils import get_md5_hash_password
from rest_framework_simplejwt.views import TokenBlacklistView, TokenObtainPairView, TokenRefreshView

from apps.audit.models import AuditLog, audit
from apps.llm.personal import PersonalModelInput, personal_status, update_personal

from .models import UserProfile

LOCK_SECONDS = 15 * 60
FAILED_ATTEMPTS = 5


def bind_access(pair):
    # SimpleJWT builds access before assigning the rotated refresh its new jti.
    token = RefreshToken(pair["refresh"])
    access = token.access_token
    access["refresh_jti"] = token["jti"]
    pair["access"] = str(access)
    return pair


class LoginInput(StrictFields, TokenObtainPairSerializer):
    def validate(self, attrs):
        trace = self.context["request"].trace_id
        account = digest(attrs["username"])
        key = "login-failures:" + account
        locked = cache.get(key, 0) >= FAILED_ATTEMPTS
        try:
            if locked or len(attrs["username"]) > 150 or len(attrs["password"]) > 128:
                raise AuthenticationFailed()
            pair = super().validate(attrs)
        except AuthenticationFailed:
            if not locked and not cache.add(key, 1, LOCK_SECONDS):
                try:
                    cache.incr(key)
                except ValueError:  # The window expired between add and incr.
                    cache.add(key, 1, LOCK_SECONDS)
            AuditLog.objects.create(
                action="login.failed",
                resource_type="user",
                resource_id=account,
                detail={"trace_id": trace, "locked": locked},
            )
            raise AuthenticationFailed("账号或密码有误，或登录暂时受限") from None
        cache.delete(key)
        audit(self.user, "login.success", self.user, trace_id=trace)
        return bind_access(pair)


class SingleUseRefreshToken(RefreshToken):
    def blacklist(self):
        entry, created = super().blacklist()
        if not created:  # A concurrent refresh or logout already consumed this token.
            raise TokenError("登录已过期")
        return entry, created


class RefreshInput(StrictFields, TokenRefreshSerializer):
    token_class = SingleUseRefreshToken
    refresh = serializers.CharField(max_length=4096)

    @transaction.atomic
    def validate(self, attrs):
        token = self.token_class(attrs["refresh"])
        user = User.objects.filter(pk=token["user_id"], is_active=True).first()
        if not user or token.get(api_settings.REVOKE_TOKEN_CLAIM) != get_md5_hash_password(
            user.password
        ):
            raise TokenError("登录已过期")
        return bind_access(super().validate(attrs))


class LogoutInput(StrictFields, TokenBlacklistSerializer):
    refresh = serializers.CharField(max_length=4096)


class Login(TokenObtainPairView):
    serializer_class = LoginInput
    throttle_scope = "login"


class Refresh(TokenRefreshView):
    serializer_class = RefreshInput
    throttle_scope = "tokens"


class Logout(TokenBlacklistView):
    serializer_class = LogoutInput
    throttle_scope = "tokens"


class Account(serializers.ModelSerializer):
    role = serializers.CharField(source="profile.role")
    org = serializers.CharField(source="profile.org")
    display_name = serializers.CharField(source="profile.display_name")
    version = serializers.IntegerField(source="profile.version")

    class Meta:
        model = User
        fields = ["id", "username", "role", "org", "display_name", "version", "is_active"]


class AccountInput(Input):
    username = serializers.RegexField(r"^[\w.@+-]+$", max_length=150)
    password = serializers.CharField(min_length=10, max_length=128, trim_whitespace=False)
    role = serializers.ChoiceField(choices=UserProfile.Role.choices)
    display_name = serializers.CharField(max_length=80, required=False)
    org = serializers.CharField(max_length=128, required=False)
    is_active = serializers.BooleanField(required=False)
    expected_version = serializers.IntegerField(required=False)


class PersonalInput(Input):
    display_name = serializers.CharField(max_length=80, required=False, allow_blank=True)
    org = serializers.CharField(max_length=128, required=False, allow_blank=True)
    llm = PersonalModelInput(required=False, allow_null=True, write_only=True)
    expected_version = serializers.IntegerField(min_value=1, required=False)


class Users(Browse):
    queryset = User.objects.filter(profile__isnull=False).select_related("profile").order_by("id")
    lookup_value_regex = "[0-9]+"
    serializer_class = Account
    roles = ADMIN

    @action(methods=["get", "patch"], detail=False, roles=ALL, write_roles=ALL)
    @transaction.atomic
    def me(self, request):
        user = request.user
        if request.method == "PATCH":
            data = checked(PersonalInput, request.data)
            data.pop("expected_version", None)
            if not data:
                raise Problem("empty_update", "请填写要修改的个人设置")
            user = self.get_queryset().select_for_update().get(pk=request.user.pk)
            expected(request, user.profile.version)
            detail = {"fields": list(data)}
            if "llm" in data:
                detail["llm"] = update_personal(user, data.pop("llm"))
            for key, value in data.items():
                setattr(user.profile, key, value)
            user.profile.version += 1
            user.profile.save()
            audit(user, "user.settings", user, **detail)
        return Response(
            {**Account(user).data, "llm": personal_status(user)},
            headers={"Cache-Control": "no-store"},
        )

    @transaction.atomic
    def create(self, request):
        data = checked(AccountInput, request.data)
        data.pop("expected_version", None)
        user = User.objects.create_user(
            data.pop("username"),
            password=data.pop("password"),
            is_active=data.pop("is_active", True),
        )
        UserProfile.objects.create(user=user, **data)
        audit(request.user, "user.create", user, role=data["role"])
        return Response(Account(user).data, status=201)

    @transaction.atomic
    def partial_update(self, request, pk=None):
        user = get_object_or_404(self.get_queryset().select_for_update(), pk=pk)
        expected(request, user.profile.version)
        inp = AccountInput(data=request.data, partial=True)
        inp.is_valid(raise_exception=True)
        data = inp.validated_data
        if "username" in data or (
            user == request.user and ("role" in data or not data.get("is_active", True))
        ):
            raise Problem("invalid_account_change", "不能更改用户名或停用、降级自己")
        audit(
            request.user,
            "user.update",
            user,
            fields=list(data),
            before=user.profile.role,
            after=data.get("role", user.profile.role),
        )
        if "password" in data:
            user.set_password(data.pop("password"))
        user.is_active = data.pop("is_active", user.is_active)
        user.save()
        for k in ("role", "org", "display_name"):
            if k in data:
                setattr(user.profile, k, data[k])
        user.profile.version += 1
        user.profile.save()
        return Response(Account(user).data)
