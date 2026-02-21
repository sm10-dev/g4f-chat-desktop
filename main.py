#!/usr/bin/env python3
"""
g4f Chat Desktop - PyWebView Launcher
"""
import sys
import threading
import webview
from pathlib import Path

current_dir = Path(__file__).parent
sys.path.insert(0, str(current_dir / "backend"))

from server import app, _find_latex_compiler, _build_latex_doc, conversations

import os
import re
import shutil
import subprocess
import tempfile


class Api:
    """
    Python-side API exposed to JavaScript via window.pywebview.api.
    Handles anything that needs native OS integration (file dialogs, etc.).
    """

    def save_pdf(self, session_id: str) -> dict:
        """
        1. Open a native Save-As dialog so the user picks a location.
        2. Generate the PDF (or .tex fallback) on the backend.
        3. Write the file directly to the chosen path.
        Returns {"success": True} or {"success": False, "error": "..."}.
        """
        try:
            chat = conversations.get(session_id)
            if not chat:
                return {"success": False, "error": "Conversation not found"}

            # ── Build a safe default filename ──────────────────────────────
            raw_title  = chat.get("title", "chat_export")[:50]
            safe_title = re.sub(r"[^\w\-]", "_", raw_title).strip("_") or "chat_export"

            compiler, engine = _find_latex_compiler()
            ext = "pdf" if compiler else "tex"

            # ── Show native Save-As dialog ─────────────────────────────────
            # webview.windows[0] is the main window created in __main__
            file_types = (
                ("PDF Document (*.pdf)",) if ext == "pdf"
                else ("LaTeX Source (*.tex)",)
            )
            result = webview.windows[0].create_file_dialog(
                dialog_type=webview.SAVE_DIALOG,
                directory=str(Path.home()),
                save_filename=f"{safe_title}.{ext}",
                file_types=file_types,
            )

            # create_file_dialog returns a tuple/list of paths, or None if cancelled
            if not result:
                return {"success": False, "error": "cancelled"}

            save_path = result[0] if isinstance(result, (list, tuple)) else result

            # ── Generate the document ──────────────────────────────────────
            latex_src = _build_latex_doc(chat)

            if compiler:
                tmpdir = tempfile.mkdtemp(prefix="g4f_export_")
                try:
                    tex_path = os.path.join(tmpdir, "chat.tex")
                    pdf_path = os.path.join(tmpdir, "chat.pdf")

                    with open(tex_path, "w", encoding="utf-8") as f:
                        f.write(latex_src)

                    for _ in range(2):
                        proc = subprocess.run(
                            [compiler, "-interaction=nonstopmode",
                             "-halt-on-error", "chat.tex"],
                            cwd=tmpdir,
                            capture_output=True,
                            timeout=90,
                        )

                    if os.path.exists(pdf_path):
                        shutil.copy2(pdf_path, save_path)
                        return {"success": True, "path": save_path, "type": "pdf"}
                    else:
                        log = proc.stdout.decode("utf-8", errors="replace")
                        print(f"[export] {engine} failed:\n{log[-3000:]}")
                        # Fall through to .tex save
                        save_path = str(Path(save_path).with_suffix(".tex"))
                finally:
                    shutil.rmtree(tmpdir, ignore_errors=True)

            # Save .tex (either fallback or no compiler)
            with open(save_path, "w", encoding="utf-8") as f:
                f.write(latex_src)
            return {"success": True, "path": save_path, "type": "tex"}

        except Exception as exc:
            import traceback
            traceback.print_exc()
            return {"success": False, "error": str(exc)}


def run_flask():
    app.run(host="127.0.0.1", port=5000, debug=False, use_reloader=False)


if __name__ == "__main__":
    flask_thread = threading.Thread(target=run_flask, daemon=True)
    flask_thread.start()

    api = Api()
    webview.create_window(
        "g4f Chat Desktop",
        "http://127.0.0.1:5000",
        width=1200,
        height=800,
        js_api=api,
    )
    webview.start(debug=False)