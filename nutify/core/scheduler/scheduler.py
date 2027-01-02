"""Send the scheduled reports at their local time."""

from __future__ import annotations

from datetime import datetime
import threading
import time

from flask import current_app, has_app_context
import pytz

from core.db.ups import db
from core.logger import get_logger

from .periods import (
    calculate_report_period as calculate_schedule_report_period,
    resolve_schedule_timezone,
)
from .timing import is_due, parse_days, utc_time_to_local

logger = get_logger('scheduler')

CHECK_INTERVAL = 15  # seconds


def calculate_report_period(period_type, target_id=None):
    """Calculate start/end datetimes for scheduler report periods."""
    fallback_tz = current_app.CACHE_TIMEZONE if has_app_context() else None
    return calculate_schedule_report_period(
        period_type=period_type,
        target_id=target_id,
        fallback_tz=fallback_tz,
    )


def schedule_timezone(schedule):
    """Return the timezone in which one schedule is expressed."""
    return resolve_schedule_timezone(
        target_id=schedule.target_id,
        fallback_tz=current_app.CACHE_TIMEZONE,
    )


def convert_utc_schedules():
    """Turn the UTC times saved by earlier versions into the local times users typed."""
    model = db.ModelClasses.ReportSchedule
    rows = model.query.filter(model.local_time.isnot(True)).all()
    for row in rows:
        saved_at = row.updated_at or row.created_at or datetime.now(pytz.UTC)
        try:
            row.time = utc_time_to_local(row.time, saved_at, schedule_timezone(row))
        except ValueError:
            logger.error("Schedule %s has an invalid time and was disabled: %r", row.id, row.time)
            row.time, row.enabled = '00:00', False
        row.local_time = True
    if rows:
        db.session.commit()
        logger.info("Converted %s report schedules to local time", len(rows))


def _report_range(schedule):
    if schedule.period_type != 'range':
        return calculate_report_period(schedule.period_type, target_id=schedule.target_id)
    if not schedule.from_date or not schedule.to_date:
        raise ValueError("range period without from/to dates")
    timezone = schedule_timezone(schedule)
    return tuple(
        value if value.tzinfo else timezone.localize(value)
        for value in (schedule.from_date, schedule.to_date)
    )


class Scheduler:
    def __init__(self):
        self.app = None
        self._thread = None

    def init_app(self, app):
        """Prepare the saved schedules and start checking them."""
        self.app = app
        with app.app_context():
            convert_utc_schedules()
            enabled = db.ModelClasses.ReportSchedule.query.filter_by(enabled=True).count()
        logger.info("Report scheduler started with %s enabled schedules", enabled)
        if not self._thread or not self._thread.is_alive():
            self._thread = threading.Thread(target=self._run, daemon=True)
            self._thread.start()

    def _run(self):
        checked_until = datetime.now(pytz.UTC)
        while True:
            time.sleep(CHECK_INTERVAL)
            now = datetime.now(pytz.UTC)
            try:
                with self.app.app_context():
                    self.run_due(checked_until, now)
            except Exception:
                # Keep the thread alive: the next round may succeed.
                logger.exception("Could not check the report schedules")
            else:
                checked_until = now

    def run_due(self, start, end):
        """Send every enabled report that falls in the interval (start, end]."""
        schedules = db.ModelClasses.ReportSchedule.query.filter_by(enabled=True).all()
        due = []
        for schedule in schedules:
            try:
                if is_due(schedule.time, parse_days(schedule.days), schedule_timezone(schedule), start, end):
                    due.append(schedule)
            except ValueError:
                logger.error("Schedule %s has an invalid time: %r", schedule.id, schedule.time)
        for schedule in due:
            schedule_id = schedule.id
            try:
                if not self._send(schedule):
                    logger.error("Scheduled report %s was not sent", schedule_id)
            except Exception:
                db.session.rollback()
                logger.exception("Scheduled report %s failed", schedule_id)

    def _send(self, schedule):
        from core.report.report import report_manager

        if not schedule.mail_config_id:
            logger.error("Schedule %s has no mail configuration", schedule.id)
            return False
        from_date, to_date = _report_range(schedule)
        logger.info("Sending scheduled report %s", schedule.id)
        return report_manager.generate_and_send_report(
            report_types=schedule.reports.split(','),
            email=None,
            from_date=from_date,
            to_date=to_date,
            period_type=schedule.period_type,
            id_email=schedule.mail_config_id,
            target_id=schedule.target_id,
        )


scheduler = Scheduler()
