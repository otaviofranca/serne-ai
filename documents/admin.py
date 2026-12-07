from django.contrib import admin

from .models import Document


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = ("original_name", "owner", "page_count", "size", "uploaded_at")
    list_filter = ("uploaded_at",)
    search_fields = ("original_name", "owner__username")
    readonly_fields = ("file", "size", "page_count", "uploaded_at")
