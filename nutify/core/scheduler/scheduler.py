"""Scheduler Module.

Implements core runtime logic and helpers used by this feature.
"""

import schedule
import threading
import time
from datetime import datetime
from flask import current_app, has_app_context
import logging
from core.db.ups import db
import pytz
from .periods import (
    calculate_report_period as calculate_schedule_report_period,
    resolve_schedule_timezone,
)


# Configure logging
scheduler_logger = logging.getLogger('scheduler')

# Global variable for ReportSchedule model
ReportSchedule = None

# Helper function to safely get the MailConfig model

def register_report_schedule_model(model_class):
    """Register the ReportSchedule model class"""
    global ReportSchedule
    ReportSchedule = model_class
    scheduler_logger.info("✅ ReportSchedule model registered")
    return True

def register_db(db_instance):
    """Register the database instance"""
    global db
    db = db_instance
    scheduler_logger.info("✅ Database instance registered")
    return True

def calculate_report_period(period_type, target_id=None):
    """Calculate start/end datetimes for scheduler report periods."""
    fallback_tz = current_app.CACHE_TIMEZONE if has_app_context() else None
    return calculate_schedule_report_period(
        period_type=period_type,
        target_id=target_id,
        fallback_tz=fallback_tz,
    )

class Scheduler:
    def __init__(self, app=None):
        """Initialize the scheduler"""
        self.app = app
        # The timezone will be set from app.CACHE_TIMEZONE in init_app
        self.tz = None
        self.scheduler_lock = threading.Lock()
        self.last_schedule_id = None
        self.report_manager = None
        self._initialized = False
        self._thread = None
        if app:
            self.init_app(app)
        scheduler_logger.info("📅 Scheduler instance created")

    def init_app(self, app):
        """Initialize scheduler with Flask app"""
        try:
            self.app = app
            scheduler_logger.info("📅 Initializing Scheduler")
            
            # Import report_manager here to avoid circular import
            from core.report import report_manager
            self.report_manager = report_manager
            self.report_manager.init_app(app)
            
            with app.app_context():
                # Set timezone from app - only source of truth
                self.tz = current_app.CACHE_TIMEZONE
                scheduler_logger.info(f"📅 Scheduler using timezone: {self.tz.zone}")
                
                # Check if ReportSchedule is available and properly initialized
                if ReportSchedule is None:
                    scheduler_logger.error("❌ ReportSchedule model is not available. Scheduler cannot be initialized.")
                    scheduler_logger.error("   This is likely because database initialization did not properly register models.")
                    scheduler_logger.error("   The application will continue without scheduled reports.")
                    return
                
                try:
                    # Verify model is properly initialized by testing a simple query
                    test_query = db.session.query(ReportSchedule).limit(1)
                    test_query.all()  # Execute query to verify it works
                    scheduler_logger.info("✅ ReportSchedule model verified to be working")
                except Exception as model_error:
                    scheduler_logger.error(f"❌ ReportSchedule model is available but not properly initialized: {str(model_error)}")
                    scheduler_logger.error("   The application will continue without scheduled reports.")
                    return
                
                # Load active schedules from database
                try:
                    schedules = ReportSchedule.query.filter_by(enabled=True).all()
                    scheduler_logger.info(f"Found {len(schedules)} enabled schedules")
                    
                    # Add jobs using schedule library
                    for sched_item in schedules:
                        self._add_job_from_schedule(sched_item)
                    
                    # Start scheduler thread
                    self.start_scheduler()
                    
                    # Mark scheduler as successfully initialized
                    self._initialized = True
                    scheduler_logger.info("✅ Scheduler successfully initialized")
                except Exception as e:
                    scheduler_logger.error(f"❌ Error loading schedules: {str(e)}")
                
        except Exception as e:
            scheduler_logger.error(f"❌ Error in init_app: {str(e)}", exc_info=True)

    def _add_job_from_schedule(self, schedule_item):
        """Add a job to the scheduler based on schedule configuration"""
        if not self.app or not self.report_manager:
            scheduler_logger.error("❌ Cannot add job: Scheduler not properly initialized")
            return False
        
        try:
            # Create job ID
            job_id = f"report_{schedule_item.id}"
            
            # Remove job if it exists
            self._remove_job(job_id)
            
            # Create job function
            def job_function():
                try:
                    with self.app.app_context():
                        scheduler_logger.info(f"⏰ Running scheduled report: {schedule_item.name if hasattr(schedule_item, 'name') else f'Schedule {schedule_item.id}'}")
                        # Get fresh data from DB in case it was updated
                        current_schedule = ReportSchedule.query.get(schedule_item.id)
                        if current_schedule and current_schedule.enabled:
                            schedule_target_id = getattr(current_schedule, 'target_id', None)
                            if current_schedule.period_type == 'range':
                                start_date = getattr(current_schedule, 'from_date', None)
                                end_date = getattr(current_schedule, 'to_date', None)
                                if not start_date or not end_date:
                                    scheduler_logger.error(
                                        f"❌ Schedule {current_schedule.id} has range period without valid from/to dates"
                                    )
                                    return

                                target_tz = resolve_schedule_timezone(
                                    target_id=schedule_target_id,
                                    fallback_tz=current_app.CACHE_TIMEZONE,
                                )
                                if start_date.tzinfo is None:
                                    start_date = target_tz.localize(start_date)
                                if end_date.tzinfo is None:
                                    end_date = target_tz.localize(end_date)
                            else:
                                start_date, end_date = calculate_report_period(
                                    current_schedule.period_type,
                                    target_id=schedule_target_id,
                                )
                            
                            # Ensure the mail_config_id is valid
                            if not current_schedule.mail_config_id:
                                scheduler_logger.error(f"❌ Schedule {current_schedule.id} has no mail_config_id, cannot send report")
                                return
                                
                            scheduler_logger.info(f"Using mail_config_id: {current_schedule.mail_config_id}")
                            
                            # Run report generation
                            self.report_manager.generate_and_send_report(
                                report_types=current_schedule.reports.split(','),
                                email=None,  # We're using mail_config_id instead
                                from_date=start_date,
                                to_date=end_date,
                                period_type=current_schedule.period_type,
                                id_email=current_schedule.mail_config_id,  # Pass the mail_config_id
                                target_id=schedule_target_id,
                            )
                        else:
                            scheduler_logger.warning(f"⚠️ Schedule {job_id} is disabled or deleted, skipping execution")
                except Exception as e:
                    scheduler_logger.error(f"❌ Error executing scheduled job {job_id}: {str(e)}")
            
            # Schedule based on cron expression
            if hasattr(schedule_item, 'cron_expression') and schedule_item.cron_expression:
                cron_parts = schedule_item.cron_expression.split()
                if len(cron_parts) == 5:
                    minute, hour, day, month, day_of_week = cron_parts
                    
                    # Configure job based on cron parts
                    if minute != "*":
                        for m in minute.split(','):
                            schedule.every().day.at(f"{hour.zfill(2)}:{m.zfill(2)}").do(job_function).tag(job_id)
                    else:
                        # For complex schedules, use a more generic approach
                        schedule.every().minute.do(
                            lambda: self._should_run_job(
                                minute, hour, day, month, day_of_week, job_function
                            )
                        ).tag(job_id)
                    
                    scheduler_logger.info(f"✅ Added job {job_id} with cron: {schedule_item.cron_expression}")
                    return True
                else:
                    scheduler_logger.error(f"❌ Invalid cron expression for schedule {schedule_item.id}")
                    return False
            else:
                # Legacy format using time and days
                time_str = schedule_item.time
                days_str = schedule_item.days
                
                # Here's where we need to adjust for timezone differences between system and app timezone
                # The schedule library uses system local time for scheduling, so we need to adjust
                # the time_str from app timezone to system local time
                
                # Parse the time string into hours and minutes (stored in UTC in the database)
                try:
                    hour, minute = map(int, time_str.split(':'))
                    
                    # Resolve schedule timezone (target-specific if available)
                    with self.app.app_context():
                        app_tz = resolve_schedule_timezone(
                            target_id=getattr(schedule_item, 'target_id', None),
                            fallback_tz=current_app.CACHE_TIMEZONE,
                        )
                
                    # Create a datetime object with today's date and the specified time in UTC
                    now = datetime.now()
                    utc_time = datetime(
                        now.year, now.month, now.day, 
                        hour=hour, minute=minute,
                        tzinfo=pytz.UTC
                    )
                    
                    # Convert from UTC to schedule timezone (for user-expected execution time)
                    app_time = utc_time.astimezone(app_tz)
                    
                    # Convert to system local time (for schedule library execution)
                    local_time = app_time.astimezone()
                    
                    # The adjusted time is what the scheduler library will use
                    adjusted_time_str = f"{local_time.hour:02d}:{local_time.minute:02d}"
                    
                    scheduler_logger.info(f"⏰ UTC time {time_str} adjusted to {adjusted_time_str} for execution (via schedule timezone {app_tz.zone})")
                    time_str = adjusted_time_str
                except Exception as e:
                    scheduler_logger.error(f"❌ Error adjusting time for timezone: {str(e)}")
                    # Continue with original time if conversion fails
                
                if days_str == "*" or days_str == "":
                    # Schedule daily job
                    schedule.every().day.at(time_str).do(job_function).tag(job_id)
                    scheduler_logger.info(f"✅ Added daily job {job_id} at {time_str}")
                else:
                    # Schedule for specific days
                    day_mapping = {
                        0: "sunday", 1: "monday", 2: "tuesday",
                        3: "wednesday", 4: "thursday", 5: "friday",
                        6: "saturday"
                    }
                    day_list = [int(d) for d in days_str.split(',') if d.strip().isdigit()]
                    for d in day_list:
                        if d in day_mapping:
                            getattr(schedule.every(), day_mapping[d]).at(time_str).do(job_function).tag(job_id)
                            scheduler_logger.info(f"✅ Added job {job_id} for {day_mapping[d]} at {time_str}")
                return True
        except Exception as e:
            scheduler_logger.error(f"❌ Error adding job {schedule_item.id}: {str(e)}")
            return False

    def _should_run_job(self, minute, hour, day, month, day_of_week, job_function):
        """Check if job should run based on cron expression"""
        # Use timezone-aware datetime with application timezone
        with self.app.app_context():
            now = datetime.now(current_app.CACHE_TIMEZONE)
        
        # Check if current time matches cron expression
        if self._match_cron(now.minute, minute) and \
           self._match_cron(now.hour, hour) and \
           self._match_cron(now.day, day) and \
           self._match_cron(now.month, month) and \
           self._match_cron(now.weekday(), day_of_week):
            job_function()
    
    def _match_cron(self, current, cron_part):
        """Check if current value matches cron part"""
        if cron_part == "*":
            return True
        
        # Handle comma-separated values
        if "," in cron_part:
            return str(current) in cron_part.split(",")
        
        # Handle ranges (e.g., "1-5")
        if "-" in cron_part:
            start, end = cron_part.split("-")
            return int(start) <= current <= int(end)
        
        # Handle step values (e.g., "*/5")
        if "/" in cron_part:
            _, step = cron_part.split("/")
            return current % int(step) == 0
        
        # Direct comparison
        return current == int(cron_part)
    
    def _remove_job(self, job_id):
        """Remove a job from the scheduler"""
        try:
            schedule.clear(job_id)
            scheduler_logger.info(f"✅ Removed job {job_id}")
            return True
        except Exception as e:
            scheduler_logger.error(f"❌ Error removing job {job_id}: {str(e)}")
            return False

    def start_scheduler(self):
        """Start the scheduler thread"""
        if not self._thread or not self._thread.is_alive():
            self._thread = threading.Thread(target=self._run_scheduler, daemon=True)
            self._thread.start()
            scheduler_logger.info("✅ Scheduler thread started")
        else:
            scheduler_logger.info("ℹ️ Scheduler thread already running")

    def _run_scheduler(self):
        """Run the scheduler loop"""
        scheduler_logger.info("🔄 Starting scheduler loop")
        try:
            while True:
                schedule.run_pending()
                time.sleep(1)
        except Exception as e:
            scheduler_logger.error(f"❌ Error in scheduler loop: {str(e)}")

    def clear_jobs_for_schedule(self, schedule_id):
        """Remove all jobs for a specific schedule"""
        try:
            scheduler_logger.info(f"Clearing jobs for schedule {schedule_id}")
            tag = f"schedule_{schedule_id}"
            schedule.clear(tag)
            scheduler_logger.info(f"Cleared jobs for schedule {schedule_id}")
            return True
        except Exception as e:
            scheduler_logger.error(f"Error clearing jobs: {str(e)}")
            return False

    def get_scheduled_jobs(self):
        """Get list of all scheduled jobs"""
        try:
            jobs = schedule.jobs
            scheduler_logger.info(f"Current scheduled jobs ({len(jobs)}):")
            for job in jobs:
                scheduler_logger.info(f"- {job}")
            return jobs
        except Exception as e:
            scheduler_logger.error(f"Error getting jobs: {str(e)}")
            return []

    def is_initialized(self):
        """Check if the scheduler has been successfully initialized"""
        return self._initialized

# Create scheduler instance
scheduler = Scheduler()
