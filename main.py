#!/usr/bin/env python3
"""
g4f Chat Desktop - PyWebView Launcher
"""
import sys
import webview
from pathlib import Path

# Add backend directory to path so we can import the Flask app
current_dir = Path(__file__).parent
sys.path.insert(0, str(current_dir / "backend"))

# Import the Flask app object from your server.py
from server import app

def main():
    print("=" * 50)
    print("🚀 Starting g4f Chat Desktop...")
    print("=" * 50)
    
    # Create a native desktop window that serves the Flask app
    webview.create_window('g4f Chat Desktop', app, width=1200, height=800)
    webview.start(debug=False)

if __name__ == '__main__':
    main()