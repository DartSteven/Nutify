"""Send the notifications of one recorded UPS event."""

from __future__ import annotations

from datetime import datetime
from threading import Thread
from typing import Any, Dict, Optional

from core.logger import system_logger as logger
from core.notifications.delay import get_notification_delay, opens_episode, wait_until_confirmed


def _dispatch(event: str, data: Dict[str, Any], metrics: Dict[str, Any], target_id: Optional[int],
              occurred_at: datetime) -> None:
    """Notify through the target channels, or by mail when no target is known."""
    if target_id is not None:
        try:
            from core.multi_nut.notifications import dispatch_target_event_notifications
            from core.multi_nut.storage import get_target_with_policy

            target, policy = get_target_with_policy(target_id)
            if target and policy:
                result = dispatch_target_event_notifications(
                    target=target,
                    policy=policy,
                    event_type=event,
                    metrics=metrics,
                    reason=str(data.get('message') or data.get('error') or ''),
                    occurred_at=occurred_at,
                )
                logger.info(
                    "Provider notification dispatch target_id=%s event=%s scope=%s success=%s",
                    target_id, event, result.get('scope'), result.get('success'),
                )
                return
            logger.warning("Could not resolve target/policy for notification target_id=%s event=%s", target_id, event)
        except Exception as exc:
            logger.error("Error dispatching provider notifications: %s", exc, exc_info=True)

    try:
        from core.mail import handle_notification

        handle_notification(data)
    except Exception as exc:
        logger.error("Error sending mail notification: %s", exc)


def notify_event(app, active_db, event_model, *, event: str, data: Dict[str, Any], metrics: Dict[str, Any],
                 settings_target_id: Optional[int], target_id: Optional[int], occurred_at: datetime) -> None:
    """Notify now, or in the background when the target uses a notification delay."""
    delay = get_notification_delay(target_id) if event_model is not None else 0
    if delay and opens_episode(event):
        def deliver_later():
            with app.app_context():
                try:
                    if wait_until_confirmed(active_db.session, event_model, event, settings_target_id, delay):
                        _dispatch(event, data, metrics, target_id, occurred_at)
                    else:
                        logger.info("Notification skipped: %s ended within %s seconds", event, delay)
                except Exception as exc:
                    logger.error("Delayed notification failed for %s: %s", event, exc, exc_info=True)
                finally:
                    active_db.session.remove()

        Thread(target=deliver_later, name=f'nutify-delay-{event}', daemon=True).start()
        return

    if delay and not wait_until_confirmed(active_db.session, event_model, event, settings_target_id, delay):
        logger.info("Notification skipped: the condition before %s lasted less than %s seconds", event, delay)
        return
    _dispatch(event, data, metrics, target_id, occurred_at)
