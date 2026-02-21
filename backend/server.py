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
import re
import subprocess
import tempfile
import shutil
import time
import datetime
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
    return value

def load_chats() -> dict:
    if CHATS_FILE.exists():
        try:
            raw = json.loads(CHATS_FILE.read_text(encoding="utf-8"))
            migrated = {sid: migrate_chat(sid, val) for sid, val in raw.items()}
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


@app.route('/api/models', methods=['GET'])
def list_models():
    try:
        return jsonify({"success": True, "models": get_available_models()})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})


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


@app.route('/api/conversations', methods=['GET'])
def list_conversations():
    summaries = []
    for cid, chat in list(conversations.items()):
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
    chat = conversations.get(session_id)
    if not chat:
        return jsonify({"success": False, "error": "Not found"}), 404
    return jsonify({"success": True, "conversation": chat})


@app.route('/api/conversations/<session_id>', methods=['DELETE'])
def delete_conversation(session_id):
    if session_id in conversations:
        del conversations[session_id]
        save_chats(conversations)
    return jsonify({"success": True})


@app.route('/api/chat', methods=['POST'])
def chat():
    try:
        data       = request.json
        message    = data.get('message', '').strip()
        model_name = data.get('model', 'gpt-4o-mini')
        session_id = data.get('session_id', 'default')

        if not message:
            return jsonify({"success": False, "error": "Empty message"})

        if session_id not in conversations:
            conversations[session_id] = {
                "id":         session_id,
                "title":      message[:60],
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
                if full_response:
                    chat_obj["messages"].append({"role": "assistant", "content": full_response})
                save_chats(conversations)

        return Response(generate(), mimetype='text/event-stream')

    except Exception as e:
        return jsonify({"success": False, "error": str(e)})


@app.route('/api/conversations/<session_id>/truncate', methods=['POST'])
def truncate_conversation(session_id):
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


# ═══════════════════════════════════════════════════════════════════════════════
# LaTeX / PDF Export
# ═══════════════════════════════════════════════════════════════════════════════

# Map from markdown language identifiers to LaTeX listings language names
_LANG_MAP = {
    'python': 'Python', 'py': 'Python',
    'javascript': 'JavaScript', 'js': 'JavaScript',
    'typescript': 'JavaScript', 'ts': 'JavaScript',
    'java': 'Java',
    'c': 'C', 'cpp': 'C++', 'c++': 'C++',
    'cs': 'C', 'csharp': 'C',
    'bash': 'bash', 'sh': 'bash', 'shell': 'bash', 'zsh': 'bash',
    'sql': 'SQL',
    'html': 'HTML', 'xml': 'XML', 'css': 'HTML',
    'r': 'R',
    'matlab': 'Matlab',
    'php': 'PHP',
    'go': 'Go',
    'rust': 'Rust',
    'ruby': 'Ruby', 'rb': 'Ruby',
    'swift': 'Swift',
    'kotlin': 'Kotlin',
    'scala': 'Scala',
}


def _latex_escape(s: str) -> str:
    """Escape LaTeX special characters in plain text (not math/code)."""
    s = s.replace('\\', '\x02BSL\x02')
    for ch, rep in [
        ('&', r'\&'),
        ('%', r'\%'),
        ('#', r'\#'),
        ('^', r'\^{}'),
        ('{', r'\{'),
        ('}', r'\}'),
        ('~', r'\textasciitilde{}'),
        ('<', r'\textless{}'),
        ('>', r'\textgreater{}'),
        ('_', r'\_'),
    ]:
        s = s.replace(ch, rep)
    s = s.replace('\x02BSL\x02', r'\textbackslash{}')
    return s


def _apply_inline_md(s: str) -> str:
    """Apply inline markdown (bold/italic/code/strike) to already-escaped text."""
    # Bold + italic  ***...***
    s = re.sub(r'\*\*\*(.+?)\*\*\*', r'\\textbf{\\textit{\1}}', s)
    # Bold  **...**
    s = re.sub(r'\*\*(.+?)\*\*', r'\\textbf{\1}', s)
    # Italic  *...*
    s = re.sub(r'\*(?!\*)(.+?)\*', r'\\textit{\1}', s)
    # Inline code  `...`
    s = re.sub(r'`([^`]+)`', r'\\texttt{\1}', s)
    # Strikethrough  ~~...~~
    s = re.sub(r'~~(.+?)~~', r'\\sout{\1}', s)
    return s


def _fmt(text: str, protected: dict) -> str:
    """
    Split text on inline placeholders, escape each plain-text part,
    apply inline markdown, then reassemble.
    """
    parts = re.split(r'(\x00PH\d+\x00)', text)
    result = []
    for p in parts:
        m = re.match(r'\x00PH(\d+)\x00', p)
        if m:
            result.append(protected.get(f'\x00PH{m.group(1)}\x00', p))
        else:
            result.append(_apply_inline_md(_latex_escape(p)))
    return ''.join(result)


def _md_to_latex(content: str) -> str:
    """
    Convert a message body (Markdown + embedded LaTeX math) to LaTeX source.

    Strategy:
      1. Extract code blocks and math into protected placeholders.
      2. Walk lines for structure (headings, lists, HR, blockquotes).
      3. Escape and apply inline markdown to all plain-text segments.
      4. Restore block placeholders in-place.
    """
    protected: dict[str, str] = {}
    pid = [0]

    def ph(latex_code: str) -> str:
        k = f'\x00PH{pid[0]}\x00'
        pid[0] += 1
        protected[k] = latex_code
        return k

    text = content

    # ── 1. Protect fenced code blocks ─────────────────────────────────────────
    def _sub_code(m):
        lang = (m.group(1) or '').strip().lower()
        body = m.group(2).rstrip('\n')
        ll   = _LANG_MAP.get(lang, '')
        opt  = f'language={ll},' if ll else ''
        latex = (
            f'\\begin{{lstlisting}}[{opt}breaklines=true,breakatwhitespace=false]\n'
            f'{body}\n'
            f'\\end{{lstlisting}}'
        )
        return f'\n{ph(latex)}\n'

    text = re.sub(r'```(\w*)\n?([\s\S]*?)```', _sub_code, text)

    # ── 2. Protect display math ────────────────────────────────────────────────
    # $$...$$
    text = re.sub(
        r'\$\$([\s\S]+?)\$\$',
        lambda m: f'\n{ph("\\[\n" + m.group(1).strip() + "\n\\]")}\n',
        text,
    )
    # \[...\]
    text = re.sub(
        r'\\\[([\s\S]+?)\\\]',
        lambda m: f'\n{ph("\\[\n" + m.group(1).strip() + "\n\\]")}\n',
        text,
    )

    # ── 3. Protect inline math ─────────────────────────────────────────────────
    # \(...\)
    text = re.sub(
        r'\\\(([\s\S]+?)\\\)',
        lambda m: ph(f'\\({m.group(1)}\\)'),
        text,
    )
    # $...$  (not $$)
    text = re.sub(
        r'(?<!\$)\$(?!\$)((?:[^$\\\n]|\\.)+?)\$',
        lambda m: ph(f'${m.group(1)}$'),
        text,
    )

    # ── 4. Line-by-line structural processing ─────────────────────────────────
    lines = text.split('\n')
    out: list[str] = []
    in_itemize   = False
    in_enumerate = False

    def close_lists():
        nonlocal in_itemize, in_enumerate
        r = []
        if in_itemize:
            r.append('\\end{itemize}')
            in_itemize = False
        if in_enumerate:
            r.append('\\end{enumerate}')
            in_enumerate = False
        return r

    for line in lines:
        stripped = line.strip()

        # Pure block placeholder (code block or display math)
        bm = re.match(r'^\x00PH(\d+)\x00$', stripped)
        if bm:
            out.extend(close_lists())
            out.append(protected.get(f'\x00PH{bm.group(1)}\x00', stripped))
            continue

        # ATX headings  # ## ### ####
        hm = re.match(r'^(#{1,6})\s+(.*)', line)
        if hm:
            out.extend(close_lists())
            level = len(hm.group(1))
            cmds  = ['\\section*', '\\subsection*', '\\subsubsection*',
                     '\\textbf', '\\textbf', '\\textbf']
            title = _fmt(hm.group(2), protected)
            if level <= 3:
                out.append(f'{cmds[level - 1]}{{{title}}}')
            else:
                out.append(f'\\textbf{{{title}}}')
            continue

        # Horizontal rule  ---  ***  ___
        if re.match(r'^[-*_]{3,}\s*$', stripped) and stripped:
            out.extend(close_lists())
            out.append('\\medskip\\hrule\\medskip')
            continue

        # Blockquote  > text
        bq = re.match(r'^>\s?(.*)', line)
        if bq:
            out.extend(close_lists())
            out.append(
                f'\\begin{{quote}}\n{_fmt(bq.group(1), protected)}\n\\end{{quote}}'
            )
            continue

        # Unordered list  - / * / +
        ulm = re.match(r'^[ \t]*[-*+]\s+(.*)', line)
        if ulm:
            if in_enumerate:
                out.extend(close_lists())
            if not in_itemize:
                out.append('\\begin{itemize}')
                in_itemize = True
            out.append(f'  \\item {_fmt(ulm.group(1), protected)}')
            continue

        # Ordered list  1. / 1)
        olm = re.match(r'^[ \t]*\d+[.)]\s+(.*)', line)
        if olm:
            if in_itemize:
                out.extend(close_lists())
            if not in_enumerate:
                out.append('\\begin{enumerate}')
                in_enumerate = True
            out.append(f'  \\item {_fmt(olm.group(1), protected)}')
            continue

        # Blank line
        if stripped == '':
            out.extend(close_lists())
            out.append('')
            continue

        # Regular text (close any open list first)
        out.extend(close_lists())
        out.append(_fmt(line, protected))

    out.extend(close_lists())
    return '\n'.join(out)


# ── LaTeX document template ────────────────────────────────────────────────────
# Uses ##PLACEHOLDER## markers replaced by Python str.replace()
_LATEX_TEMPLATE = r"""\documentclass[12pt,a4paper]{article}
\usepackage{fontspec}
\usepackage[margin=2.5cm,top=2.2cm,bottom=2.2cm]{geometry}
\usepackage{amsmath,amssymb,amsfonts}
\usepackage{listings}
\usepackage{xcolor}
\usepackage[most,breakable]{tcolorbox}
\usepackage{parskip}
\usepackage[normalem]{ulem}
\usepackage{microtype}
\usepackage[hidelinks]{hyperref}
\usepackage{fancyhdr}

% ── Color palette ─────────────────────────────────────────────────────────────
\definecolor{codebg}{RGB}{246,248,250}
\definecolor{codeframe}{RGB}{208,215,222}
\definecolor{codekey}{RGB}{0,92,197}
\definecolor{codecomment}{RGB}{106,115,125}
\definecolor{codestr}{RGB}{3,47,98}
\definecolor{usertitlebg}{RGB}{79,70,229}
\definecolor{userbg}{RGB}{238,240,255}
\definecolor{userframe}{RGB}{180,185,240}
\definecolor{assisttitlebg}{RGB}{16,130,100}
\definecolor{assistbg}{RGB}{237,248,243}
\definecolor{assistframe}{RGB}{150,210,180}

% ── listings style ────────────────────────────────────────────────────────────
\lstdefinestyle{chatcode}{
  backgroundcolor=\color{codebg},
  basicstyle=\ttfamily\small,
  breakatwhitespace=false,
  breaklines=true,
  frame=single,
  rulecolor=\color{codeframe},
  framesep=5pt,
  xleftmargin=8pt,
  xrightmargin=8pt,
  keepspaces=true,
  keywordstyle=\color{codekey}\bfseries,
  commentstyle=\color{codecomment}\itshape,
  stringstyle=\color{codestr},
  numberstyle=\tiny\color{codecomment},
  numbers=left,
  numbersep=8pt,
  showspaces=false,
  showstringspaces=false,
  tabsize=4,
}
\lstset{style=chatcode}

% ── Message box environments ──────────────────────────────────────────────────
\tcbuselibrary{skins,breakable}

\newenvironment{usermsg}{%
  \begin{tcolorbox}[
    enhanced, breakable,
    colback=userbg, colframe=userframe,
    coltitle=white, fonttitle=\bfseries\small,
    title={You},
    attach boxed title to top left={yshift=-2.5mm, xshift=8mm},
    boxed title style={
      colback=usertitlebg, colframe=usertitlebg,
      arc=3pt, boxrule=0pt,
    },
    top=5mm, left=8pt, right=8pt, bottom=6pt,
    arc=5pt, boxrule=0.6pt,
  ]%
}{%
  \end{tcolorbox}\vspace{6pt}%
}

\newenvironment{assistmsg}[1]{%
  \begin{tcolorbox}[
    enhanced, breakable,
    colback=assistbg, colframe=assistframe,
    coltitle=white, fonttitle=\bfseries\small,
    title={#1},
    attach boxed title to top left={yshift=-2.5mm, xshift=8mm},
    boxed title style={
      colback=assisttitlebg, colframe=assisttitlebg,
      arc=3pt, boxrule=0pt,
    },
    top=5mm, left=8pt, right=8pt, bottom=6pt,
    arc=5pt, boxrule=0.6pt,
  ]%
}{%
  \end{tcolorbox}\vspace{6pt}%
}

% ── Header / footer ───────────────────────────────────────────────────────────
\pagestyle{fancy}
\fancyhf{}
\fancyhead[L]{\small\textit{Chat Export}}
\fancyhead[R]{\small\textit{##DATE##}}
\fancyfoot[C]{\small\thepage}
\renewcommand{\headrulewidth}{0.4pt}
\setlength{\headheight}{15pt}

\begin{document}

% ── Title block ───────────────────────────────────────────────────────────────
\begin{center}
  {\LARGE\bfseries Chat Export}\\[6pt]
  {\normalsize ##DATE##}\\[2pt]
  {\small\textit{Model: \texttt{##MODEL##}}}
\end{center}
\vspace{4pt}
\noindent\rule{\linewidth}{0.4pt}
\vspace{10pt}

% ── Messages ──────────────────────────────────────────────────────────────────
##MESSAGES##

\end{document}
"""


def _build_latex_doc(chat_obj: dict) -> str:
    """Render a full LaTeX document string for the given chat."""
    messages = chat_obj.get('messages', [])
    model    = chat_obj.get('model', 'Unknown')
    date_str = datetime.datetime.now().strftime('%Y-%m-%d  %H:%M')

    msg_blocks: list[str] = []
    for msg in messages:
        role    = msg.get('role', 'user')
        content = msg.get('content', '')
        body    = _md_to_latex(content)

        if role == 'user':
            block = f'\\begin{{usermsg}}\n{body}\n\\end{{usermsg}}'
        else:
            safe_model = _latex_escape(model)
            block = f'\\begin{{assistmsg}}{{{safe_model}}}\n{body}\n\\end{{assistmsg}}'

        msg_blocks.append(block)

    messages_latex = '\n\n'.join(msg_blocks)

    doc = _LATEX_TEMPLATE
    doc = doc.replace('##DATE##',     _latex_escape(date_str))
    doc = doc.replace('##MODEL##',    _latex_escape(model))
    doc = doc.replace('##MESSAGES##', messages_latex)
    return doc


def _find_latex_compiler():
    """
    Return (path, engine_name) for the best available LaTeX compiler,
    or (None, None).
    Prefers xelatex (native UTF-8) > lualatex > pdflatex.
    Searches both PATH and common TeX Live installation directories.
    """
    import glob as _glob

    texlive_globs = [
        '/usr/local/texlive/*/bin/x86_64-linux',
        '/usr/local/texlive/*/bin/aarch64-linux',
        '/usr/local/texlive/*/bin/x86_64-darwin',
        '/usr/local/texlive/*/bin/universal-darwin',
        '/usr/share/texlive/bin/*',
        '/opt/texlive/*/bin/*',
        '/usr/bin',
        '/usr/local/bin',
    ]

    # Expand globs; sort descending so newer TeX Live years come first
    search_dirs = []
    for pattern in texlive_globs:
        for d in sorted(_glob.glob(pattern), reverse=True):
            if d not in search_dirs:
                search_dirs.append(d)

    for engine in ('xelatex', 'lualatex', 'pdflatex'):
        p = shutil.which(engine)          # honours PATH
        if p:
            return p, engine
        for d in search_dirs:             # manual TeX Live walk
            candidate = os.path.join(d, engine)
            if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
                return candidate, engine

    return None, None


@app.route('/api/conversations/<session_id>/export', methods=['GET'])
def export_conversation_pdf(session_id):
    """
    Export a conversation as a PDF (if a LaTeX compiler is available)
    or as a raw .tex file otherwise.
    """
    chat = conversations.get(session_id)
    if not chat:
        return jsonify({"success": False, "error": "Not found"}), 404

    try:
        latex_src = _build_latex_doc(chat)

        # Safe filename based on chat title
        raw_title  = chat.get('title', 'chat_export')[:50]
        safe_title = re.sub(r'[^\w\-]', '_', raw_title).strip('_') or 'chat_export'

        compiler, engine = _find_latex_compiler()
        print(f"[export] LaTeX compiler: {engine} → {compiler}")

        if compiler:
            tmpdir = tempfile.mkdtemp(prefix='g4f_export_')
            try:
                tex_path = os.path.join(tmpdir, 'chat.tex')
                pdf_path = os.path.join(tmpdir, 'chat.pdf')

                with open(tex_path, 'w', encoding='utf-8') as f:
                    f.write(latex_src)

                # Two passes for correct rendering of some packages
                result = None
                for _ in range(2):
                    result = subprocess.run(
                        [
                            compiler,
                            '-interaction=nonstopmode',
                            '-halt-on-error',
                            'chat.tex',
                        ],
                        cwd=tmpdir,
                        capture_output=True,
                        timeout=90,
                    )

                if os.path.exists(pdf_path):
                    with open(pdf_path, 'rb') as f:
                        pdf_data = f.read()

                    return Response(
                        pdf_data,
                        mimetype='application/pdf',
                        headers={
                            'Content-Disposition':
                                f'attachment; filename="{safe_title}.pdf"',
                        },
                    )
                else:
                    # Compilation failed – log and fall through to .tex download
                    log = (result.stdout if result else b'').decode('utf-8', errors='replace')
                    print(f"[export] {engine} compilation failed:\n{log[-3000:]}")

            finally:
                shutil.rmtree(tmpdir, ignore_errors=True)

        # ── Fallback: return the .tex source ──────────────────────────────────
        return Response(
            latex_src.encode('utf-8'),
            mimetype='application/x-latex',
            headers={
                'Content-Disposition':
                    f'attachment; filename="{safe_title}.tex"',
                'X-Export-Type': 'tex',
            },
        )

    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"success": False, "error": str(e)}), 500


# ── Dev entry point ────────────────────────────────────────────────────────────
if __name__ == '__main__':
    print("🚀 Starting g4f Chat Desktop Backend...")
    print("📍 Server will run at: http://localhost:5000")
    app.run(host='0.0.0.0', port=5000, debug=False)