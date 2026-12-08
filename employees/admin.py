from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin
from .models import EmailDelivery, EmployeeProfile


@admin.register(EmployeeProfile)
class EmployeeProfileAdmin(admin.ModelAdmin):
    list_display = ("employee_id", "company_email", "user", "is_active", "updated_at")
    list_filter = ("is_active",)
    search_fields = ("employee_id", "company_email", "user__username", "user__first_name", "user__last_name")
    autocomplete_fields = ("user",)
    readonly_fields = ("created_at", "updated_at")
    ordering = ("employee_id",)



@admin.register(EmailDelivery)
class EmailDeliveryAdmin(admin.ModelAdmin):
    """Read-only log of every e-mail the portal tried to send. Use it to see why a mail did not arrive."""
    list_display = ("created_at", "purpose", "recipient", "status", "attempts", "error")
    list_filter = ("status", "purpose")
    search_fields = ("recipient", "error")
    date_hierarchy = "created_at"
    ordering = ("-created_at",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


User = get_user_model()
admin.site.unregister(User)


@admin.register(User)
class GuardedUserAdmin(UserAdmin):
    """Django's user screen, except that a Super Admin's 'superuser' and 'active' boxes are locked and the account cannot be deleted."""

    def get_readonly_fields(self, request, obj=None):
        fields = list(super().get_readonly_fields(request, obj))
        if obj is not None and obj.is_superuser:
            fields += ["is_superuser", "is_active"]
        return fields

    def has_delete_permission(self, request, obj=None):
        if obj is not None and obj.is_superuser:
            return False
        return super().has_delete_permission(request, obj)

    def get_actions(self, request):
        actions = super().get_actions(request)
        actions.pop("delete_selected", None)                         # a bulk delete could include a Super Admin
        return actions
