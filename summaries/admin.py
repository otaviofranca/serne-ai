from django.contrib import admin

from .models import Summary


@admin.register(Summary)
class SummaryAdmin(admin.ModelAdmin):
    list_display = ("__str__", "owner", "kind", "model_name", "duration_ms", "created_at")
    list_filter = ("kind", "model_name", "created_at")
    filter_horizontal = ("documents",)
