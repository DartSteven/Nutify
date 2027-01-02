"""Shared database access for the ntfy, Telegram, and webhook providers."""

from __future__ import annotations

from core.multi_nut.target_scope import resolve_settings_target_id
from core.notifications import NOTIFICATION_EVENT_TYPES, setting_event_type

SECRET_MASK = '********'


def _get_db():
    from core.db.ups import db

    return db


def _failure(message):
    return {"success": False, "message": str(message)}


class ProviderStore:
    """Store the global configurations of one provider and its per-event routing."""

    label = ''
    model_name = ''
    channel = ''
    secret_fields = ()

    def __init__(self, logger):
        self.logger = logger

    # Provider-specific behavior

    def validate_new(self, data):
        """Return why a new configuration cannot be saved, or None."""
        return None

    def apply(self, config, data):
        """Copy the submitted fields, except secrets and the default flag, to a row."""
        raise NotImplementedError

    def unused_secrets(self, data):
        """Return the secret fields that the submitted settings no longer need."""
        return ()

    # Shared behavior

    def model(self, name=None):
        """Return a model from the central registry."""
        name = name or self.model_name
        model = getattr(getattr(_get_db(), 'ModelClasses', None), name, None)
        if model is None:
            raise RuntimeError(f"{name} model not available")
        return model

    def _configs(self):
        model = self.model()
        return model.query.filter(model.target_id.is_(None))

    def _find(self, config_id):
        return self._configs().filter(self.model().id == int(config_id)).first()

    def _make_default(self, config):
        self._configs().filter(self.model().id != config.id).update(
            {'is_default': False}, synchronize_session=False
        )
        config.is_default = True

    def serialize(self, config, include_secrets=False):
        """Return one configuration, with its secrets only for runtime callers."""
        data = config.to_dict()
        if include_secrets:
            data.update({field: str(getattr(config, field) or '') for field in self.secret_fields})
        return data

    def list_configs(self):
        try:
            model = self.model()
            rows = self._configs().order_by(model.is_default.desc(), model.id.asc()).all()
            return [self.serialize(row) for row in rows]
        except Exception as exc:
            self.logger.error(f"Error fetching {self.label} configurations: {exc}")
            return []

    def get_config(self, config_id, include_secrets=False, *, strict=False):
        try:
            config = self._find(config_id)
            return self.serialize(config, include_secrets) if config else None
        except Exception as exc:
            if strict:
                raise
            self.logger.error(f"Error fetching {self.label} configuration {config_id}: {exc}")
            return None

    def _write(self, action, operation):
        """Run one change in a transaction and translate errors into a result."""
        db = _get_db()
        try:
            result = operation(db)
            if result.get('success'):
                db.session.commit()
            else:
                db.session.rollback()
            return result
        except Exception as exc:
            db.session.rollback()
            self.logger.error(f"Error trying to {action} ({self.label}): {exc}")
            return _failure(exc)

    def _apply_secrets(self, config, data):
        """Change only the secrets that were typed; empty or masked means unchanged."""
        for field in self.secret_fields:
            value = str(data.get(field) or '').strip()
            if value and value != SECRET_MASK:
                setattr(config, field, value)
        for field in self.unused_secrets(data):
            setattr(config, field, '')

    def save_config(self, data):
        def operation(db):
            config_id = data.get('id')
            if config_id:
                config = self._find(config_id)
                if not config:
                    return _failure("Configuration not found")
            else:
                problem = self.validate_new(data)
                if problem:
                    return _failure(problem)
                config = self.model()(target_id=None, is_default=False)

            self.apply(config, data)
            self._apply_secrets(config, data)
            if not config_id:
                db.session.add(config)
            db.session.flush()
            if data.get('is_default') or self._configs().count() == 1:
                self._make_default(config)
            db.session.flush()
            return {"success": True, "config": self.serialize(config)}

        return self._write('save a configuration', operation)

    def delete_config(self, config_id):
        def operation(db):
            config = self._find(config_id)
            if not config:
                return _failure("Configuration not found")
            was_default = bool(config.is_default)

            settings = self.model('NotificationSettings')
            id_column = getattr(settings, f'id_{self.channel}')
            for row in settings.query.filter(id_column == int(config_id)).all():
                self._set_route(row, None)

            db.session.delete(config)
            db.session.flush()
            if was_default:
                remaining = self._configs().order_by(self.model().id.asc()).first()
                if remaining:
                    remaining.is_default = True
            return {"success": True, "message": "Configuration deleted successfully"}

        return self._write('delete a configuration', operation)

    def set_default_config(self, config_id):
        def operation(_db):
            config = self._find(config_id)
            if not config:
                return _failure("Configuration not found")
            self._make_default(config)
            return {"success": True, "message": "Default configuration updated successfully"}

        return self._write('set the default configuration', operation)

    # Event routing

    def _set_route(self, row, config_id):
        setattr(row, f'id_{self.channel}', config_id)
        setattr(row, f'{self.channel}_enabled', bool(config_id))

    def _route_rows(self, target_id):
        settings = self.model('NotificationSettings')
        scoped_target_id = resolve_settings_target_id(target_id)
        scope = (
            settings.target_id.is_(None)
            if scoped_target_id is None
            else settings.target_id == int(scoped_target_id)
        )
        return settings.query.filter(scope), scoped_target_id

    def save_route(self, data, target_id=None):
        """Save which configuration, if any, receives one event in one target scope."""
        def operation(db):
            event_type = setting_event_type(data.get('event_type'))
            if event_type not in NOTIFICATION_EVENT_TYPES:
                return _failure(f"Unsupported event type: {event_type}")

            config_id = None
            if data.get('enabled'):
                try:
                    config_id = int(data.get('config_id'))
                except (TypeError, ValueError):
                    return _failure("Configuration ID is required when enabling notification")
                if not self._find(config_id):
                    return _failure(f"Configuration ID {config_id} not found")

            settings = self.model('NotificationSettings')
            query, scoped_target_id = self._route_rows(target_id)
            row = query.filter(settings.event_type == event_type).first()
            if row is None:
                row = settings(event_type=event_type, enabled=False, target_id=scoped_target_id)
                db.session.add(row)
            self._set_route(row, config_id)
            return {
                "success": True,
                "target_id": scoped_target_id,
                "message": f"Notification for {event_type} updated",
            }

        return self._write('save a notification setting', operation)

    def get_routes(self, target_id=None, *, strict=False):
        """Return the event-to-configuration map for one target scope."""
        try:
            rows = self._route_rows(target_id)[0].all()
            if not rows and target_id is not None:
                # Older databases may hold target-scoped rows in the single profile.
                settings = self.model('NotificationSettings')
                rows = settings.query.filter(settings.target_id == int(target_id)).all()
            by_event = {str(row.event_type or '').upper(): row for row in rows}

            routes = {}
            for event_type in NOTIFICATION_EVENT_TYPES:
                row = by_event.get(event_type)
                config_id = getattr(row, f'id_{self.channel}', None)
                enabled = bool(getattr(row, f'{self.channel}_enabled', False) and config_id)
                routes[event_type] = {
                    'enabled': enabled,
                    'config_id': str(config_id) if enabled else '',
                    'event_type': event_type,
                }
            return routes
        except Exception as exc:
            if strict:
                raise
            self.logger.error(f"Error reading {self.label} notification settings: {exc}")
            return {}

    def get_event_config(self, event_type, target_id=None, *, strict=False):
        """Return the configuration, secrets included, selected for one event."""
        route = self.get_routes(target_id, strict=strict).get(setting_event_type(event_type), {})
        if not route.get('enabled'):
            return None
        return self.get_config(route['config_id'], include_secrets=True, strict=strict)

    def with_saved_secrets(self, data):
        """Complete a form being tested with the secrets already saved for it."""
        merged = dict(data)
        saved = self.get_config(data['id'], include_secrets=True) if data.get('id') else None
        for field in self.secret_fields:
            value = str(merged.get(field) or '').strip()
            if not value or value == SECRET_MASK:
                merged[field] = saved[field] if saved else ''
        return merged
