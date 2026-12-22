from django.contrib import admin
from .models import StockEntry, StockBaseline

@admin.register(StockEntry)
class StockEntryAdmin(admin.ModelAdmin):
    list_display = ("date", "shift", "site", "o_neg", "b_neg", "units_saved", "units_wasted", "modified_by", "updated_at")
    list_filter = ("site", "shift", "date")
    date_hierarchy = "date"
    readonly_fields = ("created_at", "updated_at", "modified_by")
    def save_model(self, request, obj, form, change):
        obj.modified_by = request.user
        super().save_model(request, obj, form, change)

@admin.register(StockBaseline)
class StockBaselineAdmin(admin.ModelAdmin):
    list_display = ("site", "o_neg", "b_neg")
