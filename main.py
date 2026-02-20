#!/usr/bin/env python3
"""
g4f Chat Desktop - PyWebView Launcher
"""
import sys
import webview
import threading
from pathlib import Path

# Add backend directory to path so we can import the Flask app
current_dir = Path(__file__).parent
sys.path.insert(0, str(current_dir / "backend"))

# Import the Flask app object from your server.py
from server import app

def run_flask():
    app.run(host="127.0.0.1", port=5000, debug=False, use_reloader=False)

if __name__ == '__main__':
    flask_thread = threading.Thread(target=run_flask, daemon=True)
    flask_thread.start()

    webview.create_window("g4f Chat Desktop", "http://127.0.0.1:5000", width=1200, height=800)
    webview.start(debug=False)