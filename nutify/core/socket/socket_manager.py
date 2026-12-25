"""
Handles the central instance of SocketIO
"""
from flask_socketio import SocketIO

# Remove the configuration from here, it will be done in app.py
socketio = SocketIO()
