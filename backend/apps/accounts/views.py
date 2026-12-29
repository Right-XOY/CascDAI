from common.api import Problem
from common.views import ADMIN, ALL, Browse, Input, checked, expected
from django.contrib.auth.models import User
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from apps.audit.models import audit

from .models import UserProfile


class Login(TokenObtainPairView):
    throttle_scope = "login"


class Refresh(TokenRefreshView):
    throttle_scope = "login"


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


class Users(Browse):
    queryset = User.objects.filter(profile__isnull=False).select_related("profile").order_by("id")
    lookup_value_regex = "[0-9]+"
    serializer_class = Account
    roles = ADMIN

    @action(methods=["get"], detail=False, roles=ALL)
    def me(self, request):
        return Response(Account(request.user).data)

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
