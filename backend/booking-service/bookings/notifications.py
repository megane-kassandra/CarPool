from .models import Notification


def notify(user_id, reservation, event, message):
    Notification.objects.create(
        user_id=user_id, reservation=reservation, event=event, message=message,
    )
