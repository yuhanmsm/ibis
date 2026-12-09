from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import AllocationRun, User

admin.site.register(User, UserAdmin)


@admin.register(AllocationRun)
class AllocationRunAdmin(admin.ModelAdmin):
    list_display = ("project", "created_at", "status", "soft_score", "time_taken")
    list_filter = ("status",)