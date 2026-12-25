"""Report Module.

Implements core runtime logic and helpers used by this feature.
"""

from datetime import datetime, timedelta
import pytz
from core.logger import report_logger as logger, get_logger
from core.battery.battery import calculate_battery_health
from core.mail import send_email, validate_emails, get_current_email_settings, get_mail_config_model
from core.multi_nut.active_target import get_primary_target_id
from core.multi_nut.target_scope import is_multi_profile, resolve_settings_target_id
from core.multi_nut.domain_proxy import (
    build_energy_cost_series,
    build_energy_payload,
    get_metric_history,
    get_metric_stats,
)
from core.report.chart_images import render_report_chart
from flask import render_template, current_app, has_app_context

logger.info("📄 Initializing report")
scheduler_logger = get_logger('scheduler')

# Used for the battery health when the UPS does not report battery.runtime.low
DEFAULT_RUNTIME_LOW_SECONDS = 300

class ReportManager:
    def __init__(self, app=None):
        logger.info("🚀 Initializing ReportManager with Schedule library")
        self.app = app
        self.tz = None  # Will be set in init_app from current_app.CACHE_TIMEZONE
        if app:
            self.init_app(app)

    def init_app(self, app):
        """Initialize the report manager with Flask app"""
        try:
            self.app = app
            with app.app_context():
                # Always use current_app.CACHE_TIMEZONE as the only source of truth
                self.tz = current_app.CACHE_TIMEZONE
                logger.info(f"✅ ReportManager initialized with timezone: {self.tz.zone}")
            return self
        except Exception as e:
            logger.error(f"Error in init_app: {str(e)}", exc_info=True)
            return self

    def _ensure_timezone(self):
        """Guarantee timezone availability before report calculations."""
        if self.tz is not None:
            return self.tz

        try:
            if has_app_context():
                app_tz = getattr(current_app, 'CACHE_TIMEZONE', None)
                if app_tz is not None:
                    self.tz = app_tz
                    return self.tz
        except Exception:
            pass

        try:
            if self.app is not None:
                app_tz = getattr(self.app, 'CACHE_TIMEZONE', None)
                if app_tz is not None:
                    self.tz = app_tz
                    return self.tz
        except Exception:
            pass

        self.tz = pytz.UTC
        logger.warning("⚠️ ReportManager timezone was missing. Falling back to UTC.")
        return self.tz
    
    def _get_server_name(self):
        """Get the server name from database without fallback"""
        try:
            from core.settings import get_server_name

            server_name = get_server_name()
            logger.debug(f"Report manager using server name: {server_name}")
            return server_name
        except Exception as e:
            logger.error(f"Failed to get server name in report manager: {str(e)}")
            raise  # Re-raise the error rather than providing a fallback

    def _resolve_target_period_args(self, from_date, to_date):
        """Resolve period arguments compatible with Multi-NUT domain proxy."""
        self._ensure_timezone()
        local_from = from_date.astimezone(self.tz)
        local_to = to_date.astimezone(self.tz)
        is_single_day = local_from.date() == local_to.date()
        if is_single_day:
            return {
                'period': 'day',
                'from_time': None,
                'to_time': None,
                'selected_date': local_from.strftime('%Y-%m-%d'),
                'selected_day': None,
                'is_single_day': True,
            }
        return {
            'period': 'range',
            'from_time': local_from.strftime('%Y-%m-%d'),
            'to_time': local_to.strftime('%Y-%m-%d'),
            'selected_date': None,
            'selected_day': None,
            'is_single_day': False,
        }

    def _load_target_metric_payload(self, target_id, metric_names, from_date, to_date, max_points=1600):
        """Load metric history and stats for a specific target."""
        period_args = self._resolve_target_period_args(from_date, to_date)
        history = get_metric_history(
            target_id=target_id,
            metric_names=metric_names,
            tz=self.tz,
            period=period_args['period'],
            from_time=period_args['from_time'],
            to_time=period_args['to_time'],
            selected_date=period_args['selected_date'],
            selected_day=period_args['selected_day'],
            max_points=max_points,
        )
        stats = get_metric_stats(history)
        return history, stats, period_args

    @staticmethod
    def _stat_or_zero(stats, metric_name):
        metric_stats = stats.get(metric_name) or {}
        return {
            'min': float(metric_stats.get('min') or 0.0),
            'max': float(metric_stats.get('max') or 0.0),
            'avg': float(metric_stats.get('avg') or 0.0),
            'current': float(metric_stats.get('current') or 0.0),
            'available': bool(metric_stats.get('available')),
        }

    def _get_energy_report_data(self, from_date, to_date, target_id):
        """Collect energy report data using existing APIs"""
        try:
            history_period = self._resolve_target_period_args(from_date, to_date)
            energy_payload = build_energy_payload(
                target_id=target_id,
                tz=self.tz,
                period=history_period['period'],
                from_time=history_period['from_time'],
                to_time=history_period['to_time'],
                selected_date=history_period['selected_date'],
                selected_day=history_period['selected_day'],
            )
            cost_trend = build_energy_cost_series(
                target_id=target_id,
                tz=self.tz,
                period=history_period['period'],
                from_time=history_period['from_time'],
                to_time=history_period['to_time'],
                selected_date=history_period['selected_date'],
                selected_day=history_period['selected_day'],
            )
            energy_stats = {
                'totalEnergy': round(float(energy_payload.get('totalEnergy', 0.0)) / 1000.0, 2),
                'totalCost': round(float(energy_payload.get('totalCost', 0.0)), 4),
                'avgLoad': round(float(energy_payload.get('avgLoad', 0.0)), 2),
                'co2': round(float(energy_payload.get('co2', 0.0)), 4),
            }
            chart_data = {
                'data': cost_trend,
                'from_date': from_date,
                'to_date': to_date,
            }
            chart_url = self._generate_chart_image(chart_data, 'energy')
            return {
                'include_energy': True,
                'energy_stats': energy_stats,
                'energy_chart_url': chart_url,
                'period_type': 'hrs' if history_period['is_single_day'] else 'days',
                'currency': energy_payload.get('currency_symbol') or '€',
            }
        except Exception as e:
            logger.error(f"Error getting energy report data: {str(e)}")
            return {'include_energy': False}

    @staticmethod
    def _battery_health(charge, runtime_seconds, runtime_low_seconds, voltage, nominal_voltage):
        """Return score and label, or 0 and 'Unknown' when the UPS reports only one useful value."""
        metrics = {}
        if charge > 0:
            metrics['battery_charge'] = charge
        if runtime_seconds > 0:
            metrics['battery_runtime'] = runtime_seconds
            metrics['battery_runtime_low'] = runtime_low_seconds or DEFAULT_RUNTIME_LOW_SECONDS
        if voltage > 0 and nominal_voltage > 0:
            metrics['battery_voltage'] = voltage
            metrics['battery_voltage_nominal'] = nominal_voltage

        score = calculate_battery_health(metrics) if len(metrics) >= 2 else None
        if score is None:
            return 0, 'Unknown'
        if score >= 80:
            return score, 'Good'
        return score, 'Fair' if score >= 50 else 'Poor'

    def _get_battery_report_data(self, from_date, to_date, target_id):
        """Collect battery report data"""
        try:
            metric_names = [
                'battery_charge',
                'battery_runtime',
                'battery_voltage',
                'battery_temperature',
                'battery_voltage_nominal',
                'battery_runtime_low',
                'input_voltage',
                'output_voltage',
            ]
            history, stats, _ = self._load_target_metric_payload(
                target_id=target_id,
                metric_names=metric_names,
                from_date=from_date,
                to_date=to_date,
                max_points=1600,
            )

            battery_charge = self._stat_or_zero(stats, 'battery_charge')
            battery_runtime = self._stat_or_zero(stats, 'battery_runtime')
            battery_voltage = self._stat_or_zero(stats, 'battery_voltage')
            battery_temperature = self._stat_or_zero(stats, 'battery_temperature')
            battery_voltage_nominal = self._stat_or_zero(stats, 'battery_voltage_nominal')
            input_voltage = self._stat_or_zero(stats, 'input_voltage')
            output_voltage = self._stat_or_zero(stats, 'output_voltage')

            runtime_avg_seconds = battery_runtime['avg']
            runtime_current_seconds = battery_runtime['current']

            # Convert runtime to minutes for template display, keep source history in seconds for chart.
            for key in ('min', 'max', 'avg', 'current'):
                battery_runtime[key] = round(float(battery_runtime[key]) / 60.0, 1)

            health_score, health = self._battery_health(
                charge=battery_charge['avg'],
                runtime_seconds=runtime_avg_seconds,
                runtime_low_seconds=self._stat_or_zero(stats, 'battery_runtime_low')['avg'],
                voltage=battery_voltage['avg'],
                nominal_voltage=battery_voltage_nominal['avg'],
            )

            has_battery_voltage = battery_voltage['avg'] > 0
            has_input_voltage = input_voltage['avg'] > 0
            has_output_voltage = output_voltage['avg'] > 0
            show_voltage_section = has_battery_voltage or has_input_voltage or has_output_voltage

            chart_timeseries = {
                'battery_charge': history.get('battery_charge') or [],
                'battery_runtime': history.get('battery_runtime') or [],
                'battery_voltage': history.get('battery_voltage') or [],
                'battery_temperature': history.get('battery_temperature') or [],
            }
            chart_url = self._generate_chart_image({'timeseries': chart_timeseries}, 'battery')

            return {
                'include_battery': True,
                'battery_stats': {
                    'battery_charge': battery_charge,
                    'battery_runtime': battery_runtime,
                    'battery_voltage': battery_voltage,
                    'battery_temperature': battery_temperature,
                    'health_score': health_score,
                    'health': health,
                    'runtime_seconds_avg': runtime_avg_seconds,
                    'runtime_seconds_current': runtime_current_seconds,
                },
                'battery_chart_url': chart_url,
                'has_battery_voltage': has_battery_voltage,
                'has_input_voltage': has_input_voltage,
                'has_output_voltage': has_output_voltage,
                'show_voltage_section': show_voltage_section,
                'input_voltage_value': input_voltage['avg'],
                'output_voltage_value': output_voltage['avg'],
            }
        except Exception as e:
            logger.error(f"Error getting battery report data: {str(e)}", exc_info=True)
            return {'include_battery': False}

    def _get_power_report_data(self, from_date, to_date, target_id):
        """Collect power report data"""
        try:
            metric_names = [
                'ups_realpower',
                'ups_load',
                'input_voltage',
                'output_voltage',
                'ups_realpower_nominal',
                'ups_power_nominal',
            ]
            history, stats, period_args = self._load_target_metric_payload(
                target_id=target_id,
                metric_names=metric_names,
                from_date=from_date,
                to_date=to_date,
                max_points=1600,
            )

            energy_payload = build_energy_payload(
                target_id=target_id,
                tz=self.tz,
                period=period_args['period'],
                from_time=period_args['from_time'],
                to_time=period_args['to_time'],
                selected_date=period_args['selected_date'],
                selected_day=period_args['selected_day'],
            )
            realpower_nominal = self._stat_or_zero(stats, 'ups_realpower_nominal')
            power_nominal = self._stat_or_zero(stats, 'ups_power_nominal')

            nominal_power = realpower_nominal['current'] or realpower_nominal['avg']
            if nominal_power <= 0:
                nominal_power = power_nominal['current'] or power_nominal['avg']

            power_stats = {
                'total_consumption': round(float(energy_payload.get('totalEnergy', 0.0)) / 1000.0, 3),
                'input_voltage': self._stat_or_zero(stats, 'input_voltage')['avg'],
                'output_voltage': self._stat_or_zero(stats, 'output_voltage')['avg'],
                'nominal_power': nominal_power,
                'load': self._stat_or_zero(stats, 'ups_load')['current'],
            }

            chart_payload = {
                'timeseries': {
                    'ups_realpower': history.get('ups_realpower') or [],
                    'ups_load': history.get('ups_load') or [],
                    'input_voltage': history.get('input_voltage') or [],
                }
            }
            chart_url = self._generate_chart_image(chart_payload, 'power')

            return {
                'include_power': True,
                'power_stats': power_stats,
                'power_chart_url': chart_url,
            }
        except Exception as e:
            logger.error(f"Error getting power report data: {str(e)}", exc_info=True)
            return {'include_power': False} 

    def _resolve_ups_event_model(self):
        """Resolve UPSEvent model with lazy ModelClasses fallback."""
        try:
            from core.db.ups import UPSEvent as direct_event_model, db as ups_db
        except Exception as exc:
            logger.error(f"Could not import core.db.ups for events: {exc}")
            return None, None

        if direct_event_model is not None:
            return direct_event_model, ups_db

        model_space = getattr(ups_db, 'ModelClasses', None)
        if model_space is None:
            try:
                from core.db.models import init_models
                from core.db.ups import register_models_from_modelclasses

                init_models(ups_db)
                model_space = getattr(ups_db, 'ModelClasses', None)
                if model_space is not None:
                    try:
                        register_models_from_modelclasses(model_space)
                    except Exception as register_exc:
                        logger.debug(f"Could not register lazy-loaded event model globally: {register_exc}")
            except Exception as exc:
                logger.error(f"Failed lazy initialization of ModelClasses for events: {exc}")

        if model_space is not None and hasattr(model_space, 'UPSEvent'):
            return model_space.UPSEvent, ups_db

        try:
            from core.db.orm.orm_ups_events import init_model

            return init_model(ups_db.Model), ups_db
        except Exception as exc:
            logger.error(f"Could not initialize UPSEvent ORM model directly: {exc}")

        return None, ups_db

    def _get_events_data(self, from_date, to_date, target_id=None):
        """Get UPS events for the report period."""
        try:
            event_model, ups_db = self._resolve_ups_event_model()
            if event_model is None:
                logger.error("UPSEvent model is not available")
                return {'include_events': False}
            if ups_db is None or not hasattr(ups_db, 'session'):
                logger.error("Database session is not available")
                return {'include_events': False}

            timestamp_field = 'timestamp_utc' if hasattr(event_model, 'timestamp_utc') else 'timestamp'
            query = ups_db.session.query(event_model)
            if target_id is not None and hasattr(event_model, 'target_id'):
                query = query.filter(event_model.target_id == int(target_id))

            if timestamp_field == 'timestamp_utc':
                query = query.filter(
                    event_model.timestamp_utc.between(from_date, to_date)
                ).order_by(event_model.timestamp_utc.desc())
            else:
                query = query.filter(
                    event_model.timestamp.between(from_date, to_date)
                ).order_by(event_model.timestamp.desc())

            events = query.all()
            if not events:
                logger.info("No UPS events found for the report period")
                return {'include_events': False}

            formatted_events = []
            for event in events:
                timestamp = getattr(event, timestamp_field, None)
                if timestamp is None:
                    continue
                if timestamp.tzinfo is None:
                    timestamp = pytz.UTC.localize(timestamp)

                formatted_events.append(
                    {
                        'timestamp': timestamp.astimezone(self.tz).strftime('%Y-%m-%d %H:%M:%S'),
                        'event_type': getattr(event, 'event_type', 'EVENT'),
                        'description': getattr(event, 'event_message', None)
                        or getattr(event, 'description', None)
                        or getattr(event, 'event_type', 'Event'),
                        'severity': getattr(event, 'severity', 'info'),
                    }
                )

            if not formatted_events:
                return {'include_events': False}

            logger.info(f"Retrieved {len(formatted_events)} UPS events for the report")
            return {
                'include_events': True,
                'events': formatted_events,
            }
        except Exception as exc:
            logger.error(f"Error getting events data: {exc}", exc_info=True)
            return {'include_events': False}

    def _generate_chart_image(self, data, chart_type):
        """Return the chart as a PNG data URL, or None so that the report is sent without it."""
        try:
            self._ensure_timezone()
            return render_report_chart(chart_type, data, self.tz)
        except Exception as exc:
            logger.error(f"Error generating {chart_type} chart image: {exc}", exc_info=True)
            return None

    def _get_voltage_report_data(self, from_date, to_date, target_id):
        """Collect voltage report data using existing APIs"""
        try:
            metric_names = [
                'input_voltage',
                'output_voltage',
                'battery_voltage',
                'input_transfer_low',
                'input_transfer_high',
                'input_frequency',
                'output_frequency',
            ]
            history, stats, _ = self._load_target_metric_payload(
                target_id=target_id,
                metric_names=metric_names,
                from_date=from_date,
                to_date=to_date,
                max_points=1600,
            )

            input_voltage = self._stat_or_zero(stats, 'input_voltage')
            output_voltage = self._stat_or_zero(stats, 'output_voltage')
            transfer_low = self._stat_or_zero(stats, 'input_transfer_low')
            transfer_high = self._stat_or_zero(stats, 'input_transfer_high')
            input_frequency = self._stat_or_zero(stats, 'input_frequency')
            output_frequency = self._stat_or_zero(stats, 'output_frequency')

            chart_payload = {
                'timeseries': {
                    'input_voltage': history.get('input_voltage') or [],
                    'output_voltage': history.get('output_voltage') or [],
                    'battery_voltage': history.get('battery_voltage') or [],
                }
            }
            chart_url = self._generate_chart_image(chart_payload, 'voltage')

            return {
                'include_voltage': True,
                'voltage_stats': {
                    'input_voltage': input_voltage['avg'],
                    'input_voltage_min': input_voltage['min'],
                    'input_voltage_max': input_voltage['max'],
                    'output_voltage': output_voltage['avg'],
                    'output_voltage_min': output_voltage['min'],
                    'output_voltage_max': output_voltage['max'],
                    'input_transfer_low': transfer_low['avg'],
                    'input_transfer_high': transfer_high['avg'],
                    'input_frequency': input_frequency['avg'],
                    'output_frequency': output_frequency['avg'],
                },
                'has_input_voltage': input_voltage['avg'] > 0,
                'has_output_voltage': output_voltage['avg'] > 0,
                'voltage_chart_url': chart_url,
            }
        except Exception as e:
            logger.error(f"Error getting voltage report data: {str(e)}", exc_info=True)
            # Return a safe structure with default values
            return {
                'include_voltage': False,
                'voltage_stats': {},
                'has_input_voltage': False,
                'has_output_voltage': False,
                'voltage_chart_url': None
            }

    def generate_report(self, from_date, to_date, report_type='daily', target_id=None):
        """Generate a report for the specified time period"""
        try:
            self._ensure_timezone()
            logger.info(f"Generating {report_type} report from {from_date} to {to_date}")
            
            # Check if dates are strings and convert to datetime if needed
            if isinstance(from_date, str):
                from_date = datetime.fromisoformat(from_date.replace('Z', '+00:00'))
            if isinstance(to_date, str):
                to_date = datetime.fromisoformat(to_date.replace('Z', '+00:00'))
            
            # Ensure dates are timezone-aware
            if from_date.tzinfo is None:
                # Always use self.tz (which is set from current_app.CACHE_TIMEZONE)
                from_date = self.tz.localize(from_date)
            if to_date.tzinfo is None:
                # Always use self.tz (which is set from current_app.CACHE_TIMEZONE)
                to_date = self.tz.localize(to_date)
            
            events_target_id = resolve_settings_target_id(target_id)
            metrics_target_id = events_target_id or get_primary_target_id()
            if metrics_target_id is None:
                return {
                    'status': 'error',
                    'message': 'No UPS configured'
                }
            if is_multi_profile():
                events_target_id = metrics_target_id

            # Get data for the report sections
            energy_data = self._get_energy_report_data(from_date, to_date, metrics_target_id)
            battery_data = self._get_battery_report_data(from_date, to_date, metrics_target_id)
            power_data = self._get_power_report_data(from_date, to_date, metrics_target_id)
            voltage_data = self._get_voltage_report_data(from_date, to_date, metrics_target_id)
            events_data = self._get_events_data(from_date, to_date, target_id=events_target_id)
            
            # Check if there's no data at all
            if (not energy_data.get('include_energy', False) and 
                not battery_data.get('include_battery', False) and 
                not power_data.get('include_power', False) and
                not voltage_data.get('include_voltage', False) and
                not events_data.get('include_events', False)):
                
                logger.warning("No data available for the report period")
                return {
                    'status': 'error',
                    'message': 'No data available for the selected period'
                }
            
            # Add additional context data for template
            current_year = datetime.now(self.tz).year
            is_problematic_provider = False  # Set this based on email provider if needed
            currency = energy_data.get('currency') or "€"
            generation_date = datetime.now(self.tz).strftime('%Y-%m-%d %H:%M:%S')
            
            # Format the report period string based on the report type
            report_period = ""
            if report_type == 'yesterday':
                # For yesterday, ensure we show a single day (same day for start and end)
                yesterday_str = from_date.astimezone(self.tz).strftime('%Y-%m-%d')
                report_period = f"{yesterday_str} 00:00 - {yesterday_str} 23:59"
            elif report_type in {'last_week', 'last_month', 'last_year'}:
                start_str = from_date.astimezone(self.tz).strftime('%Y-%m-%d')
                end_str = to_date.astimezone(self.tz).strftime('%Y-%m-%d')
                report_period = f"{start_str} 00:00 - {end_str} 23:59"
            elif report_type == 'range' or report_type == 'custom':
                # For custom range, use exact selected dates
                from_str = from_date.astimezone(self.tz).strftime('%Y-%m-%d')
                to_str = to_date.astimezone(self.tz).strftime('%Y-%m-%d')
                report_period = f"{from_str} 00:00 - {to_str} 23:59"
            else:
                # Default format
                report_period = f"{from_date.astimezone(self.tz).strftime('%Y-%m-%d %H:%M')} - {to_date.astimezone(self.tz).strftime('%Y-%m-%d %H:%M')}"
            
            # Prepare the report context with all data
            context = {
                'report_title': f"{report_type.capitalize()} UPS Report",
                'report_date': datetime.now(self.tz).strftime('%Y-%m-%d %H:%M:%S'),
                'report_period': report_period,
                'server_name': self._get_server_name(),
                'current_year': current_year,
                'is_problematic_provider': is_problematic_provider,
                'currency': currency,
                'generation_date': generation_date,
                'from_date': from_date.astimezone(self.tz).strftime('%Y-%m-%d %H:%M'),
                'to_date': to_date.astimezone(self.tz).strftime('%Y-%m-%d %H:%M'),
                **energy_data,
                **battery_data,
                **power_data,
                **voltage_data,
                **events_data
            }
            
            # Generate the HTML report
            try:
                # First try using self.app if available
                if self.app:
                    with self.app.app_context():
                        html_content = render_template('dashboard/mail/report.html', **context)
                else:
                    # Try to import current_app from Flask if self.app is not available
                    from flask import current_app
                    
                    # Check if we're already in an app context
                    if current_app:
                        html_content = render_template('dashboard/mail/report.html', **context)
                    else:
                        # If we can't access the app context, create a dummy HTML report
                        logger.warning("Cannot access Flask app context, using fallback HTML report")
                        # Create a simple HTML report as fallback
                        html_content = self._create_fallback_html_report(context)
            except Exception as e:
                logger.error(f"Error rendering HTML template: {str(e)}", exc_info=True)
                # Create a simple HTML report as fallback
                html_content = self._create_fallback_html_report(context)
            
            # Return the report data
            return {
                'status': 'success',
                'html': html_content,
                'data': context
            }
        except Exception as e:
            logger.error(f"Error generating report: {str(e)}", exc_info=True)
            return {
                'status': 'error',
                'message': f"Failed to generate report: {str(e)}"
            }

    def _create_fallback_html_report(self, context):
        """Create a simple fallback HTML report when Flask app context is not available"""
        try:
            # Basic HTML template as fallback
            html = f"""
            <!DOCTYPE html>
            <html>
            <head>
                <title>{context.get('report_title', 'UPS Report')}</title>
                <style>
                    body {{ font-family: Arial, sans-serif; margin: 40px; }}
                    h1 {{ color: #2b5797; }}
                    table {{ border-collapse: collapse; width: 100%; margin-bottom: 20px; }}
                    th, td {{ border: 1px solid #ddd; padding: 8px; text-align: left; }}
                    th {{ background-color: #f2f2f2; }}
                </style>
            </head>
            <body>
                <h1>{context.get('report_title', 'UPS Report')}</h1>
                <p>Generated on: {context.get('report_date', datetime.now(self.tz).strftime('%Y-%m-%d %H:%M:%S'))}</p>
                <p>Period: {context.get('report_period', 'Unknown period')}</p>
                
                <h2>Summary</h2>
                <p>This is a basic fallback report generated because the Flask application context was not available.</p>
                <p>Please check the application logs for more information.</p>
            """
            
            # Add energy data if available
            if context.get('include_energy', False) and 'energy_stats' in context:
                energy_stats = context['energy_stats']
                html += f"""
                <h2>Energy Consumption</h2>
                <table>
                    <tr><th>Total Energy</th><td>{energy_stats.get('totalEnergy', 0)} kWh</td></tr>
                    <tr><th>Total Cost</th><td>{energy_stats.get('totalCost', 0)}</td></tr>
                    <tr><th>Average Load</th><td>{energy_stats.get('avgLoad', 0)}%</td></tr>
                </table>
                """
            
            # Add battery data if available
            if context.get('include_battery', False) and 'battery_stats' in context:
                battery_stats = context['battery_stats']
                html += f"""
                <h2>Battery Status</h2>
                <table>
                    <tr><th>Charge</th><td>{battery_stats.get('battery_charge', {}).get('avg', 0)}%</td></tr>
                    <tr><th>Runtime</th><td>{battery_stats.get('battery_runtime', {}).get('avg', 0)} minutes</td></tr>
                </table>
                """
            
            # Add power data if available
            if context.get('include_power', False) and 'power_stats' in context:
                power_stats = context['power_stats']
                html += f"""
                <h2>Power Consumption</h2>
                <table>
                    <tr><th>Total Consumption</th><td>{power_stats.get('total_consumption', 0)} kWh</td></tr>
                    <tr><th>Load</th><td>{power_stats.get('load', 0)}%</td></tr>
                </table>
                """
                
            # Add voltage data if available
            if context.get('include_voltage', False) and 'voltage_stats' in context:
                voltage_stats = context['voltage_stats']
                html += """
                <h2>Voltage Report</h2>
                <table>
                """
                
                if context.get('has_input_voltage', False):
                    html += f"""
                    <tr><th>Input Voltage</th><td>{voltage_stats.get('input_voltage', 0)} V</td></tr>
                    <tr><th>Min/Max Input</th><td>{voltage_stats.get('input_voltage_min', 0)} / {voltage_stats.get('input_voltage_max', 0)} V</td></tr>
                    """
                
                if context.get('has_output_voltage', False):
                    html += f"""
                    <tr><th>Output Voltage</th><td>{voltage_stats.get('output_voltage', 0)} V</td></tr>
                    <tr><th>Min/Max Output</th><td>{voltage_stats.get('output_voltage_min', 0)} / {voltage_stats.get('output_voltage_max', 0)} V</td></tr>
                    """
                
                if voltage_stats.get('input_transfer_low', 0) > 0 and voltage_stats.get('input_transfer_high', 0) > 0:
                    html += f"""
                    <tr><th>Transfer Thresholds</th><td>{voltage_stats.get('input_transfer_low', 0)} - {voltage_stats.get('input_transfer_high', 0)} V</td></tr>
                    """
                
                html += "</table>"
            
            # Add events if available
            if context.get('include_events', False) and 'events' in context:
                events = context['events']
                html += f"""
                <h2>Events ({len(events)})</h2>
                <table>
                    <tr><th>Timestamp</th><th>Type</th><th>Description</th></tr>
                """
                
                for event in events[:10]:  # Limit to first 10 events
                    html += f"""
                    <tr>
                        <td>{event.get('timestamp', '')}</td>
                        <td>{event.get('event_type', '')}</td>
                        <td>{event.get('description', '')}</td>
                    </tr>
                    """
                
                if len(events) > 10:
                    html += f"<tr><td colspan='3'>... and {len(events) - 10} more events</td></tr>"
                
                html += "</table>"
            
            html += """
            </body>
            </html>
            """
            
            return html
        except Exception as e:
            logger.error(f"Error creating fallback HTML report: {str(e)}", exc_info=True)
            return f"<html><body><h1>UPS Report</h1><p>Error generating report: {str(e)}</p></body></html>"

    def send_report_email(self, from_date, to_date, recipients, report_type='daily', target_id=None):
        """Generate and send a report via email"""
        try:
            resolved_target_id = resolve_settings_target_id(target_id)

            def _scoped_mail_query(mail_model):
                query = mail_model.query
                if hasattr(mail_model, 'target_id'):
                    query = query.filter(mail_model.target_id.is_(None))
                return query

            # Get email configuration
            email_config = get_current_email_settings()
            
            # Check if email is configured by verifying email_config is a valid string (email address)
            if not email_config:
                logger.error("Email is not configured or is disabled")
                return {
                    'status': 'error',
                    'message': 'Email service is not configured or is disabled'
                }
            
            # Validate recipient emails
            if not recipients or not isinstance(recipients, list) or len(recipients) == 0:
                logger.error("No valid recipients provided for email report")
                return {
                    'status': 'error',
                    'message': 'No valid recipients provided'
                }
            
            # Validate email addresses
            validated_emails = validate_emails(recipients)
            if len(validated_emails) == 0:
                logger.error("All provided email addresses are invalid")
                return {
                    'status': 'error',
                    'message': 'All provided email addresses are invalid'
                }
            
            logger.info(f"Generating report for period {from_date} to {to_date} of type {report_type}")
            
            # Generate the report
            report_result = self.generate_report(
                from_date,
                to_date,
                report_type,
                target_id=resolved_target_id,
            )
            
            if report_result.get('status') != 'success':
                logger.error(f"Failed to generate report: {report_result.get('message')}")
                return report_result
            
            logger.info(f"Report generated successfully, preparing email for {len(validated_emails)} recipients")
            
            # Prepare subject based on report type
            period_str = f"{from_date.astimezone(self.tz).strftime('%Y-%m-%d')} to {to_date.astimezone(self.tz).strftime('%Y-%m-%d')}"
            if report_type == 'daily':
                subject = f"Daily UPS Report - {from_date.astimezone(self.tz).strftime('%Y-%m-%d')}"
            elif report_type == 'weekly':
                subject = f"Weekly UPS Report - {period_str}"
            elif report_type == 'monthly':
                subject = f"Monthly UPS Report - {from_date.astimezone(self.tz).strftime('%B %Y')}"
            else:
                subject = f"UPS Report - {period_str}"
            
            # Construct a meaningful subject
            subject = f"UPS {report_type.capitalize()} Report for {from_date.strftime('%Y-%m-%d')} to {to_date.strftime('%Y-%m-%d')}"
            
            # Add server name to subject if available
            server_name = self._get_server_name()
            if server_name:
                subject = f"{server_name} - {subject}"
            
            # Get mail configuration for SMTP settings
            MailConfig = get_mail_config_model()
            smtp_settings = {}
            
            if MailConfig:
                mail_config = _scoped_mail_query(MailConfig).order_by(MailConfig.id.asc()).first()
                if mail_config:
                    logger.info(f"Using mail configuration: SMTP={mail_config.smtp_server}:{mail_config.smtp_port}, Provider={mail_config.provider}")
                    username = str(getattr(mail_config, 'username', '') or '').strip()
                    password = ''
                    if username:
                        try:
                            password = mail_config.password
                            if password is None:
                                logger.error("❌ Mail config password is None or cannot be decrypted")
                                return {
                                    'status': 'error',
                                    'message': 'Mail configuration password cannot be decrypted. Please update your mail settings with a new password.'
                                }
                            logger.debug(f"✅ Successfully accessed mail config password (length: {len(password)})")
                        except Exception as pwd_err:
                            logger.error(f"❌ Failed to access mail config password: {str(pwd_err)}")
                            return {
                                'status': 'error',
                                'message': f'Failed to access mail configuration password: {str(pwd_err)}'
                            }

                    smtp_settings = {
                        'smtp_server': mail_config.smtp_server,  # Use smtp_server key for consistency
                        'smtp_port': mail_config.smtp_port,      # Use smtp_port key for consistency
                        'username': username,
                        'password': password,
                        'from_email': mail_config.from_email,    # Use from_email property
                        'provider': mail_config.provider,
                        'tls': mail_config.tls,                  # Use tls key for consistency
                        'tls_starttls': mail_config.tls_starttls, # Use tls_starttls key for consistency
                        # Add a longer timeout for report emails which may be larger
                        'timeout': 120  # 2 minute timeout for report sending
                    }
                else:
                    logger.error("No mail configuration found")
                    return {
                        'status': 'error',
                        'message': 'Mail configuration not found'
                    }
            else:
                logger.error("MailConfig model not available")
                return {
                    'status': 'error',
                    'message': 'Mail configuration model not available'
                }
                
            # Log report size to help diagnose potential issues
            report_size = len(report_result['html'])
            logger.info(f"Sending report email (size: {report_size} bytes) to: {', '.join(validated_emails)}")
            
            # Send the email with the report as HTML content
            to_addr = ", ".join(validated_emails) if len(validated_emails) > 1 else validated_emails[0]
            
            # Catch any exceptions during email sending for better diagnostics
            try:
                email_result = send_email(
                    to_addr=to_addr,
                    subject=subject,
                    html_content=report_result['html'],
                    smtp_settings=smtp_settings
                )
                
                success, message = email_result
                if not success:
                    logger.error(f"Failed to send email: {message}")
                    return {
                        'status': 'error',
                        'message': f"Failed to send email: {message}"
                    }
                
                logger.info(f"Successfully sent {report_type} report email to {len(validated_emails)} recipients")
                return {
                    'status': 'success',
                    'message': f"Successfully sent report to {len(validated_emails)} recipients"
                }
            except Exception as email_err:
                logger.error(f"Exception during email sending: {str(email_err)}", exc_info=True)
                return {
                    'status': 'error',
                    'message': f"Exception during email sending: {str(email_err)}"
                }
            
        except Exception as e:
            logger.error(f"Error sending report email: {str(e)}", exc_info=True)
            return {
                'status': 'error',
                'message': f"Failed to send report email: {str(e)}"
            }

    def _normalize_report_template_data(self, report_data):
        """Ensure report template fields are always present with safe defaults."""
        self._ensure_timezone()
        normalized = dict(report_data or {})

        def _ensure_metric_block(container, key):
            value = container.get(key)
            if not isinstance(value, dict):
                container[key] = {'avg': 0, 'min': 0, 'max': 0, 'current': 0}
                return
            value.setdefault('avg', 0)
            value.setdefault('min', 0)
            value.setdefault('max', 0)
            value.setdefault('current', 0)

        energy_stats = normalized.get('energy_stats')
        if not isinstance(energy_stats, dict):
            energy_stats = {}
        energy_stats.setdefault('totalEnergy', 0)
        energy_stats.setdefault('totalCost', 0)
        energy_stats.setdefault('avgLoad', 0)
        energy_stats.setdefault('co2', 0)
        normalized['energy_stats'] = energy_stats
        normalized.setdefault('energy_chart_url', None)

        battery_stats = normalized.get('battery_stats')
        if not isinstance(battery_stats, dict):
            battery_stats = {}
        _ensure_metric_block(battery_stats, 'battery_charge')
        _ensure_metric_block(battery_stats, 'battery_runtime')
        _ensure_metric_block(battery_stats, 'battery_voltage')
        battery_stats.setdefault('health_score', 0)
        battery_stats.setdefault('health', 'Unknown')
        normalized['battery_stats'] = battery_stats
        normalized.setdefault('battery_chart_url', None)
        normalized.setdefault('show_voltage_section', False)
        normalized.setdefault('has_battery_voltage', False)
        normalized.setdefault('has_input_voltage', False)
        normalized.setdefault('has_output_voltage', False)
        normalized.setdefault('input_voltage_value', 0)
        normalized.setdefault('output_voltage_value', 0)

        power_stats = normalized.get('power_stats')
        if not isinstance(power_stats, dict):
            power_stats = {}
        power_stats.setdefault('total_consumption', 0)
        power_stats.setdefault('input_voltage', 0)
        power_stats.setdefault('output_voltage', 0)
        power_stats.setdefault('nominal_power', 0)
        power_stats.setdefault('load', 0)
        normalized['power_stats'] = power_stats
        normalized.setdefault('power_chart_url', None)

        voltage_stats = normalized.get('voltage_stats')
        if not isinstance(voltage_stats, dict):
            voltage_stats = {}
        voltage_stats.setdefault('input_voltage', 0)
        voltage_stats.setdefault('input_voltage_min', 0)
        voltage_stats.setdefault('input_voltage_max', 0)
        voltage_stats.setdefault('output_voltage', 0)
        voltage_stats.setdefault('output_voltage_min', 0)
        voltage_stats.setdefault('output_voltage_max', 0)
        voltage_stats.setdefault('input_transfer_low', 0)
        voltage_stats.setdefault('input_transfer_high', 0)
        normalized['voltage_stats'] = voltage_stats
        normalized.setdefault('voltage_chart_url', None)

        events = normalized.get('events')
        if not isinstance(events, list):
            normalized['events'] = []

        normalized.setdefault('currency', '€')
        normalized.setdefault('server_name', 'UPS')
        normalized.setdefault('report_period', '')
        normalized.setdefault('generation_date', datetime.now(self.tz).strftime('%Y-%m-%d %H:%M:%S'))
        normalized.setdefault('current_year', datetime.now(self.tz).year)
        normalized.setdefault('is_problematic_provider', False)

        normalized.setdefault('include_energy', False)
        normalized.setdefault('include_battery', False)
        normalized.setdefault('include_power', False)
        normalized.setdefault('include_voltage', False)
        normalized.setdefault('include_events', False)
        return normalized

    def generate_and_send_report(
        self,
        report_types,
        email,
        from_date,
        to_date,
        period_type='daily',
        id_email=None,
        target_id=None,
    ):
        """
        Generate and send a report with the specified parameters.
        This method is used by the scheduler to send reports.
        
        Args:
            report_types: List of report types to include
            email: Email address to send the report to
            from_date: Start date for the report
            to_date: End date for the report
            period_type: Type of report period (daily, weekly, monthly, range)
            id_email: ID of the email configuration to use
            target_id: UPS target scope for multi-UPS shared database mode
            
        Returns:
            bool: True if the report was successfully sent, False otherwise
        """
        try:
            self._ensure_timezone()
            logger.info(f"Generating and sending report for {period_type} period from {from_date} to {to_date}")
            logger.info(f"Selected report types: {report_types}")
            
            # Make sure we have a Flask app - try to get it from current_app if self.app is not set
            app_is_available = False
            app_context = None
            
            if self.app:
                app_is_available = True
                app_context = self.app.app_context()
            else:
                try:
                    if has_app_context():
                        app_is_available = True
                    else:
                        # Try to get current_app
                        try:
                            app_is_available = current_app._get_current_object() is not None
                            logger.debug("Using Flask current_app for report generation")
                        except Exception:
                            app_is_available = False
                except Exception:
                    app_is_available = False
            
            if not app_is_available:
                logger.warning("Flask app not available for report generation - this is expected when run from scheduler")

            resolved_target_id = resolve_settings_target_id(target_id)

            def _scoped_mail_query(mail_model):
                query = mail_model.query
                if hasattr(mail_model, 'target_id'):
                    query = query.filter(mail_model.target_id.is_(None))
                return query
            
            # Initialize recipient list
            recipients = []
            
            # Get MailConfig if id_email is provided - this takes precedence
            if id_email:
                try:
                    MailConfig = get_mail_config_model()
                    if MailConfig:
                        logger.info(f"Looking up email configuration with ID {id_email}")
                        mail_query = _scoped_mail_query(MailConfig)
                        mail_config = mail_query.filter(MailConfig.id == int(id_email)).first()
                        if mail_config:
                            logger.info(f"Found mail configuration with ID {id_email}: {mail_config.username}")
                            # Use to_email from mail_config if available
                            if hasattr(mail_config, 'to_email') and mail_config.to_email:
                                recipients = [mail_config.to_email]
                                logger.info(f"Using to_email from email configuration: {recipients}")
                            else:
                                # If no to_email, use the username as email
                                recipients = [mail_config.username]
                                logger.info(f"No to_email in mail config, using username as email: {recipients}")
                        else:
                            logger.error(f"Email configuration with ID {id_email} not found")
                            return False
                except Exception as e:
                    logger.error(f"Error getting email configuration: {str(e)}")
                    return False
            
            # Only use the email parameter if recipients list is still empty (no valid id_email)
            if not recipients:
                # Check if email is a string, convert to list if needed
                if isinstance(email, str):
                    recipients = [email]
                    logger.debug(f"Converted email string '{email}' to list")
                elif isinstance(email, list):
                    recipients = email
                    logger.debug(f"Using email list with {len(recipients)} recipients")
                else:
                    logger.error(f"Invalid email format: {type(email)}")
                    return False
            
            # Log the final recipients
            logger.info(f"Sending report to: {recipients}")
            
            # Generate the report according to selected report types
            report_result = self.generate_report(
                from_date,
                to_date,
                period_type,
                target_id=resolved_target_id,
            )
            
            if report_result.get('status') != 'success':
                logger.error(f"Failed to generate report: {report_result.get('message')}")
                return False
            
            # Get report data
            report_data = report_result.get('data', {})
            
            # Modify the report data to include only selected report types
            # Convert report_types to a list if it's a string
            if isinstance(report_types, str):
                report_types = [type_name.strip() for type_name in report_types.split(',')]
            
            # Apply selections based on report types
            if report_types:
                selected = {str(item).strip().lower() for item in report_types if str(item).strip()}
                report_data['include_energy'] = (
                    'energy' in selected and bool(report_data.get('include_energy', False))
                )
                report_data['include_battery'] = (
                    'battery' in selected and bool(report_data.get('include_battery', False))
                )
                report_data['include_power'] = (
                    'power' in selected and bool(report_data.get('include_power', False))
                )
                report_data['include_voltage'] = (
                    'voltage' in selected and bool(report_data.get('include_voltage', False))
                )
                report_data['include_events'] = (
                    'events' in selected and bool(report_data.get('include_events', False))
                )
                
                logger.info(f"Filtered report sections based on selection: Energy={report_data.get('include_energy')}, Battery={report_data.get('include_battery')}, Power={report_data.get('include_power')}, Voltage={report_data.get('include_voltage')}, Events={report_data.get('include_events')}")

            report_data = self._normalize_report_template_data(report_data)
            
            # Re-generate the HTML with the filtered data
            try:
                # First try using self.app if available
                if app_is_available:
                    if app_context:
                        with app_context:
                            html_content = render_template('dashboard/mail/report.html', **report_data)
                    else:
                        # Already in an app context
                        html_content = render_template('dashboard/mail/report.html', **report_data)
                else:
                    # If we can't access the app context, create a dummy HTML report
                    logger.warning("Cannot access Flask app context, using fallback HTML report")
                    # Create a simple HTML report as fallback
                    html_content = self._create_fallback_html_report(report_data)
            except Exception as e:
                logger.error(f"Error rendering filtered HTML template: {str(e)}", exc_info=True)
                # Try fallback
                html_content = self._create_fallback_html_report(report_data)
            
            # Prepare subject based on report types and period
            period_str = f"{from_date.astimezone(self.tz).strftime('%Y-%m-%d')} to {to_date.astimezone(self.tz).strftime('%Y-%m-%d')}"
            if period_type == 'daily':
                subject = f"Daily UPS Report - {from_date.astimezone(self.tz).strftime('%Y-%m-%d')}"
            elif period_type == 'weekly':
                subject = f"Weekly UPS Report - {period_str}"
            elif period_type == 'monthly':
                # Format the month name properly for the subject
                month_name = from_date.astimezone(self.tz).strftime('%B %Y')
                subject = f"Monthly UPS Report - {month_name}"
            elif period_type == 'yearly':
                subject = f"Yearly UPS Report - {from_date.astimezone(self.tz).strftime('%Y')}"
            else:
                subject = f"UPS Report - {period_str}"
            
            # Add selected report types to the subject
            report_type_names = []
            for report_type in report_types:
                report_type_names.append(report_type.capitalize())
            
            if report_type_names:
                subject += f" ({', '.join(report_type_names)})"
            
            # Add server name to subject if available
            server_name = self._get_server_name()
            if server_name:
                subject = f"{server_name} - {subject}"
                
            # Note: report_period is now properly formatted in generate_report
            # and doesn't need to be overridden here.
            
            # Send the email with the report as HTML content
            MailConfig = get_mail_config_model()
            smtp_settings = {}
            
            if MailConfig:
                # If we have id_email, use that specific mail config
                if id_email:
                    mail_query = _scoped_mail_query(MailConfig)
                    mail_config = mail_query.filter(MailConfig.id == int(id_email)).first()
                    if mail_config:
                        logger.debug(f"Using mail configuration with ID {id_email} for SMTP settings")
                        username = str(getattr(mail_config, 'username', '') or '').strip()
                        password = ''
                        if username:
                            password = mail_config.password or ''
                        smtp_settings = {
                            'host': mail_config.smtp_server,
                            'port': mail_config.smtp_port,
                            'username': username,
                            'password': password,
                            'from_email': mail_config.from_email or mail_config.username,
                            'from_name': 'UPS Monitor',
                            'tls': bool(mail_config.tls),
                            'tls_starttls': bool(mail_config.tls_starttls),
                            'provider': mail_config.provider
                        }
                    else:
                        logger.error(f"Mail configuration with ID {id_email} not found")
                        return False
                # No fallback to default mail config - require explicit selection
                elif recipients:
                    # Use the first mail config only for SMTP settings, not for recipient address
                    # We already have a recipient from the previous steps
                    mail_query = _scoped_mail_query(MailConfig)
                    mail_config = mail_query.order_by(MailConfig.is_default.desc(), MailConfig.id.asc()).first()
                    if mail_config:
                        logger.debug("Using mail configuration for SMTP settings only (not for recipient)")
                        username = str(getattr(mail_config, 'username', '') or '').strip()
                        password = ''
                        if username:
                            password = mail_config.password or ''
                        smtp_settings = {
                            'host': mail_config.smtp_server,
                            'port': mail_config.smtp_port,
                            'username': username,
                            'password': password,
                            'from_email': mail_config.from_email or mail_config.username,
                            'from_name': 'UPS Monitor',
                            'tls': bool(mail_config.tls),
                            'tls_starttls': bool(mail_config.tls_starttls),
                            'provider': mail_config.provider
                        }
                    else:
                        logger.error("No mail configuration found for SMTP settings")
                        return False
                else:
                    logger.error("No mail configuration ID provided and no recipients set")
                    return False
            else:
                logger.error("MailConfig model not available")
                return False
            
            # Validate recipient emails
            validated_emails = validate_emails(recipients)
            if len(validated_emails) == 0:
                logger.error("All provided email addresses are invalid")
                return False
            
            # Send the email
            to_addr = ", ".join(validated_emails) if len(validated_emails) > 1 else validated_emails[0]
            email_result = send_email(
                to_addr=to_addr,
                subject=subject,
                html_content=html_content,
                smtp_settings=smtp_settings
            )
            
            success, message = email_result
            if not success:
                logger.error(f"Failed to send email: {message}")
                return False
            
            logger.info(f"Successfully sent report email to {len(validated_emails)} recipients")
            return True
                
        except Exception as e:
            logger.error(f"Error generating and sending report: {str(e)}", exc_info=True)
            return False


# Initialize the manager
report_manager = ReportManager()
