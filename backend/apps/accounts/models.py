from django.db import models


class UserProfile(models.Model):
    class Role(models.TextChoices):
        FIELD_OFFICER = "field_officer", "一线人员"
        EXPERT = "expert", "专家"
        ADMIN = "admin", "管理员"

    user = models.OneToOneField(
        "auth.User", primary_key=True, on_delete=models.CASCADE, related_name="profile"
    )
    role = models.CharField(max_length=20, choices=Role.choices)
    display_name = models.CharField(max_length=80, blank=True)
    org = models.CharField(max_length=128, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    version = models.PositiveIntegerField(default=1)

    class Meta:
        db_table = "user_profiles"
