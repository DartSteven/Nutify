#!/usr/bin/env python3
"""NOTIFYCMD program: upsmon runs it for every UPS event.

Usage:
  ups_notifier.py ups@hostname ONBATT
  ups_notifier.py "UPS ups@localhost on battery"

It opens the Nutify database in a small application of its own, records the
event and sends the notifications configured for that UPS.
"""

import logging
import os
from pathlib import Path
import sys

APP_DIR = str(Path(__file__).resolve().parents[2])
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)
# Python puts the folder of this script first; its modules must not hide others.
sys.path[:] = [entry for entry in sys.path if entry != str(Path(__file__).resolve().parent)]

LOG_FILE = '/var/log/nut/notifier.log'

logger = logging.getLogger('ups_notifier')


def configure_logging():
    """Write to the NUT log folder when it exists, otherwise to standard error."""
    try:
        handler = logging.FileHandler(LOG_FILE)
    except OSError:
        handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter('[%(asctime)s] %(levelname)s %(message)s', '%Y-%m-%d %H:%M:%S'))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False


def create_notifier_app():
    """Build an application with only the database, its models and the mail templates."""
    from flask import Flask
    import pytz

    from core.db.model_classes import init_model_classes, register_models_for_global_access
    from core.db.ups import db
    from core.settings import DB_URI, get_target_timezone
    from core.template_loader import configure_template_loader

    app = Flask('nutify_notifier')
    app.config.update(
        SECRET_KEY=os.environ['SECRET_KEY'],
        SQLALCHEMY_DATABASE_URI=DB_URI,
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
    )
    app.CACHE_TIMEZONE = pytz.timezone(get_target_timezone())
    configure_template_loader(app, app_root=APP_DIR)
    db.init_app(app)
    with app.app_context():
        db.ModelClasses = init_model_classes(db, lambda: app.CACHE_TIMEZONE)
        register_models_for_global_access(db.ModelClasses, db)
    return app


def main(arguments=None, environment=None):
    """Process one event and return the exit code."""
    configure_logging()
    environment = os.environ if environment is None else environment
    arguments = sys.argv[1:] if arguments is None else arguments
    if not environment.get('SECRET_KEY'):
        logger.error('SECRET_KEY is not set: stored credentials cannot be read')
        return 1
    try:
        from core.events.upsmon_message import parse_notification

        ups_name, event_type = parse_notification(arguments, environment)
        if not event_type:
            logger.error('Unrecognized notification: %s', arguments)
            return 1

        app = create_notifier_app()
        with app.app_context():
            from core.events.upsmon_event import process_event

            success, outcome = process_event(ups_name, event_type)
    except Exception:
        logger.exception('Could not process the event %s', arguments)
        return 1
    logger.log(logging.INFO if success else logging.ERROR,
               '%s %s: %s', event_type, ups_name or '(no UPS name)', outcome)
    return 0 if success else 1


if __name__ == '__main__':
    sys.exit(main())
