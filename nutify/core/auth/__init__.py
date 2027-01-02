"""
Authentication Module

This module provides authentication functionality for the Nutify application.
It handles login/logout, session management, and authentication decorators.
"""

from functools import wraps
from flask import g, has_app_context, session, request, jsonify, redirect, url_for
from typing import Optional, Dict, Any
import os
import secrets
try:
    from flask_login import (
        LoginManager,
        current_user as flask_current_user,
        login_user as flask_login_user,
        logout_user as flask_logout_user,
    )
except Exception:  # pragma: no cover - optional dependency guard
    LoginManager = None
    flask_current_user = None
    flask_login_user = None
    flask_logout_user = None

# These will be set during initialization
LoginAuth = None
logger = None
login_manager = LoginManager() if LoginManager else None
_user_loader_registered = False
_setup_locked = False


def _mark_auth_metadata(func, kind: str, detail: str = ''):
    """Attach auth metadata so runtime route introspection can classify access rules."""
    setattr(func, '_nutify_auth_kind', str(kind or '').strip())
    setattr(func, '_nutify_auth_detail', str(detail or '').strip())
    return func


def _ensure_user_loader_registered() -> None:
    """Register a safe Flask-Login user_loader (works even before DB auth model is ready)."""
    global _user_loader_registered
    if not login_manager or _user_loader_registered:
        return

    @login_manager.user_loader
    def _load_user_by_id(user_id):
        if not LoginAuth:
            return None
        try:
            return LoginAuth.query.filter_by(id=int(user_id), is_active=True).first()
        except Exception:
            return None

    _user_loader_registered = True


def _get_env_flag(name: str) -> bool:
    """Check if an environment variable is set to a truthy value."""
    value = os.getenv(name, '').strip().lower()
    return value in {'1', 'true', 'yes', 'on'}

def is_auth_disabled() -> bool:
    """Check if authentication is disabled via environment variable."""
    return _get_env_flag('DISABLE_AUTH')

def init_auth_module(login_model, auth_logger=None):
    """
    Initialize the authentication module with the LoginAuth model and logger.
    
    Args:
        login_model: The LoginAuth model class
        auth_logger: Logger instance for authentication operations
    """
    global LoginAuth, logger
    LoginAuth = login_model
    logger = auth_logger

    _ensure_user_loader_registered()

    if logger:
        logger.info("🔐 Authentication module initialized")


def _sync_session_from_user(user) -> None:
    """Keep legacy session fields in sync with authenticated user."""
    if not user:
        return
    session['user_id'] = user.id
    session['username'] = user.username
    session['last_login'] = user.last_login.isoformat() if user.last_login else None
    session['role'] = getattr(user, 'role', 'administrator' if user.id == 1 else 'user')
    session.permanent = True

def get_session_user():
    """Return the active account behind the session, read from the database.

    The session cookie only identifies the account. Its state and role always
    come from the database, so disabling, deleting or demoting a user takes
    effect on the next request.
    """
    user_id = session.get('user_id')
    if not user_id or not LoginAuth:
        return None

    cached = g.get('nutify_session_user') if has_app_context() else None
    if cached and cached[0] == user_id:
        return cached[1]

    try:
        user = LoginAuth.query.filter_by(id=int(user_id), is_active=True).first()
    except Exception as exc:
        if logger:
            logger.error(f"🔐 Could not verify the session account: {str(exc)}")
        return None

    if user:
        _sync_session_from_user(user)
    g.nutify_session_user = (user_id, user)
    return user


def forget_session_user() -> None:
    """Drop the per-request account cache after a login, logout or role change."""
    g.pop('nutify_session_user', None)


def _has_admin_role(user) -> bool:
    role = str(getattr(user, 'role', '') or '').strip().lower()
    return role == 'administrator' or bool(getattr(user, 'is_admin', False))


def is_authenticated() -> bool:
    """Return True when the session belongs to an active account."""
    return is_auth_disabled() or get_session_user() is not None


def get_current_user() -> Optional[Dict[str, Any]]:
    """Return id, username, last login and role of the current user, or None."""
    if is_auth_disabled():
        return {
            'id': 1,
            'username': 'admin',
            'last_login': None,
            'role': 'administrator'
        }
    user = get_session_user()
    if not user:
        return None
    return {
        'id': user.id,
        'username': user.username,
        'last_login': user.last_login.isoformat() if user.last_login else None,
        'role': 'administrator' if _has_admin_role(user) else (user.role or 'user'),
    }


def is_admin() -> bool:
    """Return True when the current account has administrator rights."""
    if is_auth_disabled():
        return True
    user = get_session_user()
    return bool(user and _has_admin_role(user))

def login_authenticated_user(user, auth_method: str = 'local'):
    """Establish a fresh session for an already authenticated active user."""
    if not user or not getattr(user, 'is_active', False):
        return None
    session.clear()
    if flask_login_user is not None:
        flask_login_user(user, remember=False, fresh=True)
    _sync_session_from_user(user)
    session['auth_method'] = str(auth_method or 'local')
    forget_session_user()
    return user


def login_user(username: str, password: str) -> bool:
    """
    Authenticate and login a user.
    
    Args:
        username: Username for authentication
        password: Password for authentication
        
    Returns:
        bool: True if login successful, False otherwise
    """
    if not LoginAuth:
        if logger:
            logger.error("🔐 LoginAuth model not initialized")
        return False
    
    user = LoginAuth.authenticate_user(username, password)
    if user:
        login_authenticated_user(user, auth_method='local')
        
        if logger:
            logger.info(f"🔐 User {username} logged in successfully")
        return True
    
    if logger:
        logger.warning(f"🔐 Failed login attempt for user: {username}")
    return False

def logout_user() -> None:
    """Logout the current user by clearing the session."""
    username = session.get('username', 'unknown')
    if flask_logout_user is not None:
        try:
            flask_logout_user()
        except Exception:
            pass
    session.clear()
    forget_session_user()
    
    if logger:
        logger.info(f"🔐 User {username} logged out")

def require_auth(f):
    """
    Decorator to require authentication for a route.
    
    Args:
        f: The function to decorate
        
    Returns:
        The decorated function
    """
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if is_auth_disabled():
            return f(*args, **kwargs)

        # First check if login system is configured
        if not is_login_configured():
            if request.is_json:
                return jsonify({'error': 'Login system not configured'}), 503
            else:
                return redirect(url_for('auth.setup'))
        
        if not is_authenticated():
            if request.is_json:
                return jsonify({'error': 'Authentication required'}), 401
            else:
                return redirect(url_for('auth.login'))
        return f(*args, **kwargs)
    return _mark_auth_metadata(decorated_function, 'session')

def require_auth_json(f):
    """
    Decorator to require authentication for JSON API routes.
    
    Args:
        f: The function to decorate
        
    Returns:
        The decorated function
    """
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if is_auth_disabled():
            return f(*args, **kwargs)

        # First check if login system is configured
        if not is_login_configured():
            return jsonify({'error': 'Login system not configured'}), 503
        
        if not is_authenticated():
            return jsonify({'error': 'Authentication required'}), 401
        return f(*args, **kwargs)
    return _mark_auth_metadata(decorated_function, 'session', 'JSON session auth')

def require_admin(f):
    """
    Decorator to require admin privileges for a route.
    
    Args:
        f: The function to decorate
        
    Returns:
        The decorated function
    """
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if is_auth_disabled():
            return f(*args, **kwargs)

        # First check if login system is configured
        if not is_login_configured():
            if request.is_json:
                return jsonify({'error': 'Login system not configured'}), 503
            else:
                return redirect(url_for('auth.setup'))
        
        if not is_authenticated():
            if request.is_json:
                return jsonify({'error': 'Authentication required'}), 401
            else:
                return redirect(url_for('auth.login'))
        
        if not is_admin():
            if request.is_json:
                return jsonify({'error': 'Admin privileges required'}), 403
            else:
                return redirect(url_for('auth.login'))
        
        return f(*args, **kwargs)
    return _mark_auth_metadata(decorated_function, 'admin')

def current_user_has_permission(page_name) -> bool:
    """Return True when the current user may use the given section."""
    if is_admin():
        return True
    user = get_session_user()
    return bool(user and user.has_permission(page_name))


def current_user_has_options_tab(*tabs: str) -> bool:
    """Return True when the current user was granted one of the settings tabs."""
    if is_admin():
        return True
    user = get_session_user()
    if not user:
        return False
    granted = user.get_options_tabs() or {}
    return any(bool(granted.get(tab)) for tab in tabs)


def require_options_tab(*tabs: str):
    """Allow administrators and users who were granted one of the settings tabs."""
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if not is_login_configured():
                return jsonify({'error': 'Login system not configured'}), 503
            if not is_authenticated():
                return jsonify({'error': 'Authentication required'}), 401
            if not current_user_has_options_tab(*tabs):
                return jsonify({'error': f"Settings tab required: {' or '.join(tabs)}"}), 403
            return f(*args, **kwargs)
        return _mark_auth_metadata(decorated_function, 'permission', f"settings tab {' or '.join(tabs)}")
    return decorator


def require_permission(page_name):
    """
    Decorator to require specific page permission for a route.
    
    Args:
        page_name: The name of the page permission to check
        
    Returns:
        The decorated function
    """
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if is_auth_disabled():
                return f(*args, **kwargs)

            # First check if login system is configured
            if not is_login_configured():
                if request.is_json:
                    return jsonify({'error': 'Login system not configured'}), 503
                else:
                    return redirect(url_for('auth.setup'))
            
            if not is_authenticated():
                if request.is_json:
                    return jsonify({'error': 'Authentication required'}), 401
                else:
                    return redirect(url_for('auth.login'))
            
            if current_user_has_permission(page_name):
                return f(*args, **kwargs)

            if logger:
                logger.info(f"🔐 Access denied: the current user lacks permission for {page_name}")
            if request.is_json:
                return jsonify({'error': f'Access denied to {page_name} page'}), 403
            return "Access denied", 403
        
        return _mark_auth_metadata(decorated_function, 'permission', page_name)
    return decorator

def lock_setup() -> None:
    """Keep the first-run setup closed because accounts could not be loaded."""
    global _setup_locked
    _setup_locked = True


def is_login_configured() -> bool:
    """
    Check if login system is configured.

    Setup pages are public only while this is False, so a database error counts
    as configured: nobody can create an administrator during an outage.
    """
    if is_auth_disabled():
        return True
    if not LoginAuth:
        return _setup_locked
    try:
        return LoginAuth.is_login_configured()
    except Exception as e:
        if logger:
            logger.error(f"🔐 Could not check the login configuration, setup stays closed: {str(e)}")
        return True

def setup_session_config(app):
    """
    Configure Flask session settings for authentication.
    
    Args:
        app: Flask application instance
    """
    # Generate a secret key if not set
    if not app.config.get('SECRET_KEY'):
        app.config['SECRET_KEY'] = secrets.token_hex(32)
        if logger:
            logger.info("🔐 Generated new secret key for session management")
    
    # Configure session settings
    app.config['SESSION_PERMANENT'] = False
    app.config['PERMANENT_SESSION_LIFETIME'] = 24 * 60 * 60  # 24 hours

    if login_manager:
        _ensure_user_loader_registered()
        login_manager.login_view = 'auth.login'
        login_manager.session_protection = 'basic'
        login_manager.init_app(app)
        if logger:
            logger.info("🔐 Flask-Login initialized")
    
    if logger:
        logger.info("🔐 Session configuration completed") 
