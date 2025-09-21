from django.contrib import admin
from .models import Flow, Step, Transition, FlowSession, FlowVersion

class TransitionInline(admin.TabularInline):
    model = Transition
    extra = 0
    fk_name = "source_step"

@admin.register(Step)
class StepAdmin(admin.ModelAdmin):
    list_display = ("flow", "key", "kind")
    list_filter = ("flow", "kind")
    search_fields = ("key",)
    inlines = [TransitionInline]

@admin.register(Flow)
class FlowAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "version", "is_active", "entry_step")
    search_fields = ("name", "slug")

@admin.register(FlowSession)
class FlowSessionAdmin(admin.ModelAdmin):
    list_display = ("chat_id", "flow", "current_step", "status", "last_activity_at")
    list_filter = ("status", "flow")
    search_fields = ("chat_id",)

admin.site.register(FlowVersion)
