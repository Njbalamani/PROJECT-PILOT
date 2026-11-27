"""Signal handlers that turn domain changes into activity and notifications."""

from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver

from .models import Notification, Task, TaskComment
from .services import log_activity, notify, notify_mentions


@receiver(pre_save, sender=Task)
def remember_task_assignee(sender, instance: Task, **kwargs):
    if instance.pk:
        previous = sender.objects.filter(pk=instance.pk).values_list("assignee_id", flat=True).first()
        instance._previous_assignee_id = previous
    else:
        instance._previous_assignee_id = None


@receiver(post_save, sender=Task)
def task_activity(sender, instance: Task, created: bool, **kwargs):
    if created:
        log_activity(
            instance.organization,
            instance.reporter,
            "created task",
            f"Created “{instance.title}” in {instance.project.name}",
            project=instance.project,
            task=instance,
            metadata={"priority": instance.priority, "status": instance.status},
        )
    previous = getattr(instance, "_previous_assignee_id", None)
    if previous != instance.assignee_id and instance.assignee:
        log_activity(
            instance.organization,
            instance.reporter,
            "reassigned task",
            f"Assigned “{instance.title}” to {instance.assignee.get_full_name()}",
            project=instance.project,
            task=instance,
        )
    if previous != instance.assignee_id and instance.assignee:
        notify(
            instance.assignee,
            instance.organization,
            instance.reporter,
            Notification.KIND_TASK_ASSIGNED,
            "You were assigned a task",
            instance.title,
            f"/tasks/{instance.id}/",
            {"task_id": instance.id},
        )


@receiver(post_save, sender=TaskComment)
def comment_activity(sender, instance: TaskComment, created: bool, **kwargs):
    if not created:
        return
    task = instance.task
    log_activity(
        task.organization,
        instance.author,
        "commented",
        f"Commented on “{task.title}”",
        project=task.project,
        task=task,
        metadata={"comment_id": instance.id},
    )
    notify_mentions(instance)
    recipient = task.assignee if task.assignee != instance.author else task.reporter
    if recipient and recipient != instance.author:
        notify(
            recipient,
            task.organization,
            instance.author,
            Notification.KIND_COMMENT,
            f"New comment on {task.title}",
            instance.body[:300],
            f"/tasks/{task.id}/",
            {"task_id": task.id, "comment_id": instance.id},
        )
