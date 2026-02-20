#!/usr/bin/env python3
"""
g4f Chat Desktop - Backend Server
"""
from flask import Flask, request, jsonify, send_from_directory, Response
from flask_cors import CORS
import g4f
from g4f.models import ModelUtils
import json
import os
from pathlib import Path

base_dir = Path(__file__).resolve().parent.parent
g4f_data_dir = base_dir / "har_and_cookies"
g4f_data_dir.mkdir(parents=True, exist_ok=True)

# Ensure folder permissions (important on Linux)
try:
    os.chmod(g4f_data_dir, 0o777)
except Exception:
    pass

# Create dummy HAR file if missing (prevents crashes)
dummy_har = g4f_data_dir / "default.har"
if not dummy_har.exists():
    dummy_har.write_text(json.dumps({}))

# Tell g4f EXACTLY where to read/write data
os.environ["G4F_HOME"] = str(g4f_data_dir)

try:
    from g4f.cookies import set_cookies_dir
    set_cookies_dir(str(g4f_data_dir))
except Exception:
    pass

app = Flask(__name__, 
            static_folder='../frontend',
            template_folder='../frontend')
CORS(app)

# Store conversation history per session (in production, use database)
conversations = {}

def get_available_models():
    """Get all available models from g4f"""
    models = []
    try:
        # Get all models from g4f
        from g4f.models import ModelUtils
        for model_name, model_obj in ModelUtils.convert.items():
            models.append({
                "name": model_name,
                "provider": model_obj.best_provider.__name__ if hasattr(model_obj, 'best_provider') and model_obj.best_provider else "Unknown"
            })
    except Exception as e:
        print(f"Error getting models: {e}")
        # Fallback to common models
        models = [
            {"name": "gpt-4o-mini", "provider": "Multiple"},
            {"name": "gpt-4o", "provider": "Multiple"},
            {"name": "claude-3-opus", "provider": "Multiple"},
            {"name": "claude-3-sonnet", "provider": "Multiple"},
        ]
    return sorted(models, key=lambda x: x['name'])

@app.route('/')
def index():
    """Serve the main HTML page"""
    return send_from_directory('../frontend', 'index.html')

@app.route('/api/models', methods=['GET'])
def list_models():
    """API endpoint to get available models"""
    try:
        models = get_available_models()
        return jsonify({"success": True, "models": models})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})

@app.route('/api/chat', methods=['POST'])
def chat():
    try:
        data = request.json
        message = data.get('message', '').strip()
        model_name = data.get('model', 'gpt-4o-mini')
        session_id = data.get('session_id', 'default')

        if not message:
            return jsonify({"success": False, "error": "Empty message"})

        if session_id not in conversations:
            conversations[session_id] = []

        conversations[session_id].append({
            "role": "user",
            "content": message
        })

        def generate():
            full_response = ""

            try:
                stream = g4f.ChatCompletion.create(
                    model=model_name,
                    messages=conversations[session_id],
                    stream=True,
                    ignore_working=True
                )

                for chunk in stream:

                    token = None

                    # ⭐ Handle OpenAI-style dict responses
                    if isinstance(chunk, dict):
                        try:
                            token = chunk["choices"][0]["delta"].get("content")
                        except Exception:
                            token = None

                    # ⭐ Handle plain text providers
                    elif isinstance(chunk, str):
                        token = chunk

                    if token:
                        full_response += token
                        yield f"data: {json.dumps({'chunk': token})}\n\n"

            except Exception as e:
                yield f"data: {json.dumps({'error': str(e)})}\n\n"

        return Response(generate(), mimetype='text/event-stream')

    except Exception as e:
        return jsonify({"success": False, "error": str(e)})

@app.route('/api/clear', methods=['POST'])
def clear_conversation():
    """Clear conversation history"""
    try:
        data = request.json
        session_id = data.get('session_id', 'default')
        if session_id in conversations:
            del conversations[session_id]
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})

if __name__ == '__main__':
    print("🚀 Starting g4f Chat Desktop Backend...")
    print("📍 Server will run at: http://localhost:5000")
    print("📱 Open this URL in your browser or Electron app")
    app.run(host='0.0.0.0', port=5000, debug=False)
