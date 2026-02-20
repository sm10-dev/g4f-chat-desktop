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
import time
from pathlib import Path

base_dir = Path(__file__).resolve().parent.parent
g4f_data_dir = base_dir / "har_and_cookies"
g4f_data_dir.mkdir(parents=True, exist_ok=True)

try:
    os.chmod(g4f_data_dir, 0o777)
except Exception:
    pass

dummy_har = g4f_data_dir / "default.har"
if not dummy_har.exists():
    dummy_har.write_text(json.dumps({}))

os.environ["G4F_HOME"] = str(g4f_data_dir)

try:
    from g4f.cookies import set_cookies_dir
    set_cookies_dir(str(g4f_data_dir))
except Exception:
    pass

# ── Persistence paths ──────────────────────────────────────────────────────────
CHATS_FILE    = g4f_data_dir / "conversations.json"
SETTINGS_FILE = g4f_data_dir / "settings.json"

def migrate_chat(session_id: str, value) -> dict:
    """Convert old format (bare list of messages) to new dict format."""
    if isinstance(value, list):
        messages = value
        title = next(
            (m["content"][:60] for m in messages if m.get("role") == "user"),
            session_id
        )
        return {
            "id":         session_id,
            "title":      title,
            "model":      "",
            "messages":   messages,
            "created_at": 0.0,
            "updated_at": 0.0,
        }
    return value  # already new format

def load_chats() -> dict:
    if CHATS_FILE.exists():
        try:
            raw = json.loads(CHATS_FILE.read_text(encoding="utf-8"))
            migrated = {sid: migrate_chat(sid, val) for sid, val in raw.items()}
            # If anything changed, write the upgraded file right away
            if any(isinstance(raw[k], list) for k in raw):
                print("Migrating conversations.json to new format…")
                CHATS_FILE.write_text(
                    json.dumps(migrated, ensure_ascii=False, indent=2), encoding="utf-8"
                )
            return migrated
        except Exception as e:
            print(f"Error loading chats: {e}")
    return {}

def save_chats(data: dict):
    CHATS_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

def load_settings() -> dict:
    if SETTINGS_FILE.exists():
        try:
            return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}

def save_settings(data: dict):
    SETTINGS_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

# In-memory store (kept in sync with disk)
conversations: dict = load_chats()

# ── Flask app ──────────────────────────────────────────────────────────────────
app = Flask(__name__,
            static_folder='static',
            template_folder='../frontend')
CORS(app)


def get_available_models():
    models = []
    try:
        for model_name, model_obj in ModelUtils.convert.items():
            models.append({
                "name": model_name,
                "provider": model_obj.best_provider.__name__
                            if hasattr(model_obj, 'best_provider') and model_obj.best_provider
                            else "Unknown"
            })
    except Exception as e:
        print(f"Error getting models: {e}")
        models = [
            {"name": "gpt-4o-mini", "provider": "Multiple"},
            {"name": "gpt-4o",      "provider": "Multiple"},
        ]
    return sorted(models, key=lambda x: x['name'])


@app.route('/')
def index():
    return send_from_directory('../frontend', 'index.html')


# ── Models ─────────────────────────────────────────────────────────────────────
@app.route('/api/models', methods=['GET'])
def list_models():
    try:
        return jsonify({"success": True, "models": get_available_models()})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})


# ── Settings (last model) ──────────────────────────────────────────────────────
@app.route('/api/settings', methods=['GET'])
def get_settings():
    return jsonify({"success": True, "settings": load_settings()})

@app.route('/api/settings', methods=['POST'])
def update_settings():
    try:
        data    = request.json or {}
        current = load_settings()
        current.update(data)
        save_settings(current)
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})


# ── Chat list ──────────────────────────────────────────────────────────────────
@app.route('/api/conversations', methods=['GET'])
def list_conversations():
    """Return all chats sorted newest-first (metadata only, no messages)."""
    summaries = []
    for cid, chat in list(conversations.items()):
        # Safety: migrate any lingering old-format entries in memory
        if isinstance(chat, list):
            chat = migrate_chat(cid, chat)
            conversations[cid] = chat
        summaries.append({
            "id":         cid,
            "title":      chat.get("title", "New Chat"),
            "updated_at": chat.get("updated_at", 0),
            "model":      chat.get("model", ""),
        })
    summaries.sort(key=lambda x: x["updated_at"], reverse=True)
    return jsonify({"success": True, "conversations": summaries})


@app.route('/api/conversations/<session_id>', methods=['GET'])
def get_conversation(session_id):
    """Return full message history for one chat."""
    chat = conversations.get(session_id)
    if not chat:
        return jsonify({"success": False, "error": "Not found"}), 404
    return jsonify({"success": True, "conversation": chat})


@app.route('/api/conversations/<session_id>', methods=['DELETE'])
def delete_conversation(session_id):
    """Delete a chat permanently."""
    if session_id in conversations:
        del conversations[session_id]
        save_chats(conversations)
    return jsonify({"success": True})


# ── Chat (streaming) ───────────────────────────────────────────────────────────
@app.route('/api/chat', methods=['POST'])
def chat():
    try:
        data       = request.json
        message    = data.get('message', '').strip()
        model_name = data.get('model', 'gpt-4o-mini')
        session_id = data.get('session_id', 'default')

        if not message:
            return jsonify({"success": False, "error": "Empty message"})

        # Create chat record if it doesn't exist yet
        if session_id not in conversations:
            conversations[session_id] = {
                "id":         session_id,
                "title":      message[:60],   # first user message becomes title
                "model":      model_name,
                "messages":   [],
                "created_at": time.time(),
                "updated_at": time.time(),
            }

        chat_obj = conversations[session_id]
        chat_obj["updated_at"] = time.time()
        chat_obj["model"]      = model_name

        chat_obj["messages"].append({"role": "user", "content": message})

        def generate():
            full_response = ""
            try:
                stream = g4f.ChatCompletion.create(
                    model=model_name,
                    messages=chat_obj["messages"],
                    stream=True,
                    ignore_working=True,
                )

                for chunk in stream:
                    token = None
                    if isinstance(chunk, dict):
                        try:
                            token = chunk["choices"][0]["delta"].get("content")
                        except Exception:
                            pass
                    elif isinstance(chunk, str):
                        token = chunk

                    if token:
                        full_response += token
                        yield f"data: {json.dumps({'chunk': token})}\n\n"

            except Exception as e:
                yield f"data: {json.dumps({'error': str(e)})}\n\n"
            finally:
                # Save the completed assistant reply to disk
                if full_response:
                    chat_obj["messages"].append({"role": "assistant", "content": full_response})
                save_chats(conversations)

        return Response(generate(), mimetype='text/event-stream')

    except Exception as e:
        return jsonify({"success": False, "error": str(e)})


# ── Truncate conversation from a message index ────────────────────────────────
@app.route('/api/conversations/<session_id>/truncate', methods=['POST'])
def truncate_conversation(session_id):
    """Delete all messages from `from_index` onwards, so a prompt can be re-run."""
    try:
        data       = request.json
        from_index = data.get('from_index')
        if from_index is None:
            return jsonify({"success": False, "error": "from_index required"}), 400

        chat = conversations.get(session_id)
        if not chat:
            return jsonify({"success": False, "error": "Not found"}), 404

        chat["messages"]   = chat["messages"][:from_index]
        chat["updated_at"] = time.time()
        save_chats(conversations)
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})


# ── Legacy clear endpoint (kept for compatibility) ─────────────────────────────
@app.route('/api/clear', methods=['POST'])
def clear_conversation():
    try:
        data       = request.json
        session_id = data.get('session_id', 'default')
        if session_id in conversations:
            del conversations[session_id]
            save_chats(conversations)
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})


if __name__ == '__main__':
    print("🚀 Starting g4f Chat Desktop Backend...")
    print("📍 Server will run at: http://localhost:5000")
    app.run(host='0.0.0.0', port=5000, debug=False)