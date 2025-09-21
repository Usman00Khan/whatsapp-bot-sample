from django.db import models
from django.utils import timezone

class Flow(models.Model):
    name = models.CharField(max_length=80)
    slug = models.SlugField(unique=True)
    is_active = models.BooleanField(default=True)
    version = models.PositiveIntegerField(default=1)
    default_context = models.JSONField(default=dict, blank=True)
    entry_step = models.ForeignKey("Step", null=True, blank=True, on_delete=models.SET_NULL, related_name="entry_for_flows")

    def __str__(self):
        return f"{self.name} v{self.version}"

class Step(models.Model):
    KIND_CHOICES = [
        ("send", "Send Text/Template"),
        ("ask", "Ask (expect reply)"),
        ("api", "API Call"),
        ("decision", "Decision/Branch"),
        ("end", "End"),
    ]
    flow = models.ForeignKey(Flow, on_delete=models.CASCADE)
    key = models.SlugField()  # unique per flow
    kind = models.CharField(max_length=16, choices=KIND_CHOICES)
    config = models.JSONField(default=dict, blank=True)

    class Meta:
        unique_together = ("flow", "key")

    def __str__(self):
        return f"{self.flow.slug}:{self.key}"

class Transition(models.Model):
    source_step = models.ForeignKey(Step, on_delete=models.CASCADE, related_name="outgoing")
    target_step = models.ForeignKey(Step, on_delete=models.CASCADE, related_name="incoming")
    condition = models.CharField(max_length=256, blank=True, default="")  # tiny expression
    priority = models.PositiveIntegerField(default=1)

    class Meta:
        ordering = ["priority", "id"]

    def __str__(self):
        return f"{self.source_step} -> {self.target_step} [{self.condition or 'always'}]"

class FlowSession(models.Model):
    STATUS_CHOICES = [("active", "Active"), ("ended", "Ended"), ("errored", "Errored")]
    chat_id = models.CharField(max_length=64, db_index=True)  # phone or wa id
    flow = models.ForeignKey(Flow, on_delete=models.PROTECT)
    current_step = models.ForeignKey(Step, on_delete=models.PROTECT, null=True)
    context = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default="active")
    flow_version = models.PositiveIntegerField(default=1)
    last_activity_at = models.DateTimeField(default=timezone.now)

    def __str__(self):
        return f"Session({self.chat_id}, {self.flow.slug}, step={self.current_step and self.current_step.key})"

class FlowVersion(models.Model):
    flow = models.ForeignKey(Flow, on_delete=models.CASCADE)
    version = models.PositiveIntegerField()
    snapshot = models.JSONField()  # store steps + transitions
    published_at = models.DateTimeField(default=timezone.now)

    class Meta:
        unique_together = ("flow", "version")

    def __str__(self):
        return f"{self.flow.slug}@{self.version}"
