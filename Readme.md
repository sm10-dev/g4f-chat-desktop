# g4f Chat Desktop

A free, offline-capable AI chat desktop application built with [gpt4free (g4f)](https://github.com/xtekky/gpt4free), Flask, and PyWebView. Runs as a native desktop window — no browser required — with persistent chat history, real-time streaming responses, full Markdown and LaTeX math rendering, syntax-highlighted code blocks, and one-click PDF export.

---

# Important Note

I have personally tested this using GPT-OSS-120B and r1-1776 models. This was mostly vibe coded using Claude Sonnet 4.6 Extended Thinking. So expect some issues.

---

## Table of Contents

- [Features](#features)
- [Requirements](#requirements)
- [Installation](#installation)
- [Running the App](#running-the-app)
- [Project Structure](#project-structure)
- [Feature Details](#feature-details)
- [PDF Export & LaTeX](#pdf-export--latex)
- [Configuration & Data Storage](#configuration--data-storage)
- [Troubleshooting](#troubleshooting)

---

## Features

### Core Chat
- **Free AI access** via [gpt4free](https://github.com/xtekky/gpt4free) — no API key required
- **Multiple models** — switch between any model supported by g4f (GPT-4o, GPT-4o-mini, and many others) from a sidebar dropdown
- **Real-time streaming** — responses stream token-by-token as they are generated
- **Stop generation** — cancel an in-progress response at any time with the stop button
- **Model memory** — the last selected model is remembered across sessions

### Conversations
- **Persistent history** — all conversations are saved to disk in `har_and_cookies/conversations.json` and survive app restarts
- **Sidebar conversation list** — all chats listed and sorted newest-first, each showing its title and the model used
- **Auto-titled chats** — the first user message becomes the chat title automatically
- **New chat** — start a fresh conversation at any time without losing existing ones
- **Delete conversations** — remove any chat permanently via a confirmation dialog (trash icon in the sidebar)
- **Per-chat model tracking** — switching to an old chat restores the model that was used in it

### Message Editing
- **Edit & rerun** — click the pencil icon on any user message to edit it inline; saving truncates all messages from that point onward and re-submits, giving a clean regeneration without restarting the chat
- **Copy message** — copy any full message (user or assistant) to clipboard with a single click
- **Copy code** — each code block has its own Copy button that copies only the raw code

### Rendering
- **Markdown rendering** — full CommonMark + GFM: headings, bold, italic, strikethrough, blockquotes, ordered and unordered lists, horizontal rules, inline code, and fenced code blocks
- **Syntax highlighting** — code blocks are highlighted via [highlight.js](https://highlightjs.org/) with a dark GitHub theme; the language label is shown in the block header
- **LaTeX math rendering** — equations rendered beautifully via [KaTeX](https://katex.org/) supporting all four delimiter styles:
  - `$$...$$` and `\[...\]` for display (block) equations
  - `$...$` and `\(...\)` for inline equations

### PDF Export
- **One-click export** — Export PDF button appears in the toolbar whenever a conversation is open
- **Native Save-As dialog** — uses PyWebView's native OS file dialog so you choose exactly where to save the file
- **Full LaTeX typesetting** — the entire conversation is converted to a beautifully typeset PDF with:
  - Colour-coded message boxes (purple for user, green for assistant)
  - Syntax-highlighted code blocks via the `listings` package with line numbers
  - All equations rendered natively in LaTeX math mode
  - Proper heading hierarchy, lists, blockquotes, bold, italic, inline code
  - Page numbers, header with date and model name
- **Automatic compiler detection** — searches PATH and all common TeX Live installation paths; prefers `xelatex` (native UTF-8) over `lualatex` over `pdflatex`
- **Graceful `.tex` fallback** — if no LaTeX compiler is found, the raw `.tex` source is saved instead so you can compile it elsewhere

### UI & UX
- **Dark theme** — ChatGPT-inspired dark colour scheme throughout
- **Responsive layout** — collapsible sidebar on narrow screens via a hamburger menu button
- **Auto-resize input** — the message textarea grows as you type and resets after sending
- **Status bar** — live feedback at the bottom of the input area (thinking, ready, export status, errors)
- **Keyboard shortcut** — press `Enter` to send; `Shift+Enter` for a newline

---

## Requirements

### Python — pip packages

Install all dependencies with:

```bash
pip install flask flask-cors g4f pywebview
```

| Package | Purpose |
|---|---|
| `flask` | Backend HTTP server serving the API and frontend |
| `flask-cors` | Allows the PyWebView window to call the Flask API without CORS errors |
| `g4f` | gpt4free — provides free access to multiple AI models |
| `pywebview` | Wraps the app in a native desktop window and provides the native file-save dialog |

> **Note — PyWebView system dependencies (Linux):** PyWebView on Linux renders using the system's WebKit (GTK). You may need to install the following system packages:
> ```bash
> # Debian / Ubuntu
> sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-3.0 gir1.2-webkit2-4.0
>
> # Fedora / RHEL
> sudo dnf install python3-gobject webkit2gtk3
>
> # Arch
> sudo pacman -S python-gobject webkit2gtk
> ```

---

### LaTeX — for PDF export

PDF export requires a LaTeX distribution with `xelatex` (recommended) or `pdflatex`.

**Install TeX Live (recommended):**

```bash
# Debian / Ubuntu
sudo apt install texlive-full

# Or a lighter subset that covers everything this app needs:
sudo apt install texlive-xetex texlive-latex-extra texlive-fonts-recommended

# Fedora / RHEL
sudo dnf install texlive-xetex texlive-collection-latexextra

# Arch
sudo pacman -S texlive-most

# macOS (via Homebrew)
brew install --cask mactex

# Windows
# Install MiKTeX from https://miktex.org/download
# MiKTeX auto-installs missing packages on first run
```

The following LaTeX packages are used by the PDF export template. All are included in `texlive-latex-extra` and `texlive-full`:

| Package | Purpose |
|---|---|
| `fontspec` | Native UTF-8 font handling (xelatex / lualatex) |
| `geometry` | Page margins and dimensions |
| `amsmath` | Mathematical typesetting |
| `amssymb` | Mathematical symbols |
| `amsfonts` | Mathematical fonts |
| `listings` | Syntax-highlighted code blocks with line numbers |
| `xcolor` | Colour definitions for message boxes and code highlighting |
| `tcolorbox` | Rounded, coloured message boxes for user and assistant turns |
| `parskip` | Paragraph spacing (no indent, space between paragraphs) |
| `ulem` | Strikethrough text (`\sout{}`) |
| `microtype` | Improved text justification and kerning |
| `hyperref` | Clickable links in the PDF (hidden borders) |
| `fancyhdr` | Custom page headers and footers |

> **Verifying your installation:**
> ```bash
> xelatex --version
> # Should print something like: XeTeX 3.141592653-2.6-0.999xx
> ```

---

## Installation

```bash
# 1. Clone the repository
git clone https://github.com/yourname/g4f-chat-desktop.git
cd g4f-chat-desktop

# 2. (Optional but recommended) create a virtual environment
python -m venv venv
source venv/bin/activate      # Linux / macOS
venv\Scripts\activate         # Windows

# 3. Install Python dependencies
pip install flask flask-cors g4f pywebview

# 4. Install LaTeX (see section above for your OS)
```

---

## Running the App

```bash
python main.py
```

The app will:
1. Start the Flask backend on `http://127.0.0.1:5000`
2. Open a native desktop window pointing at that address
3. Load your previous conversations from disk automatically

> **First run note:** g4f may take a moment to initialise and enumerate available models. If the model list shows an error, wait a few seconds and refresh — the backend is likely still starting up.

---

## Project Structure

```
.
├── main.py                      # PyWebView launcher; exposes Python API to JS
├── backend/
│   └── server.py                # Flask app: chat API, conversation storage, PDF export
├── frontend/
│   └── index.html               # Single-page UI (HTML + CSS + JS, all inline)
├── har_and_cookies/             # Runtime data directory (auto-created)
│   ├── conversations.json       # All chat history
│   ├── settings.json            # Last-used model preference
│   └── default.har              # Dummy HAR file required by g4f
└── package.json
```

---

## Feature Details

### Conversation Persistence

Conversations are stored as a JSON file at `har_and_cookies/conversations.json`. Each entry contains:

- Unique session ID
- Title (first 60 characters of the opening user message)
- Model name used
- Full message history (`role` + `content` for each turn)
- `created_at` and `updated_at` UNIX timestamps

The file is written to disk after every assistant reply and after every delete or truncate operation, so history is never lost even if the app is force-closed mid-conversation.

### Message Editing & Rerun

Clicking the pencil icon on any user message opens an inline textarea pre-filled with the original message text. Clicking **Save & Rerun**:

1. Calls `POST /api/conversations/<id>/truncate` to delete all messages from that index onward on the backend
2. Removes those message DOM nodes from the page
3. Injects the edited text into the input field and calls `sendMessage()` — so the full streaming flow runs as normal

This means the edited message and the new response are both stored properly in history.

### Streaming

The Flask `/api/chat` endpoint returns a `text/event-stream` (`Content-Type: text/event-stream`) response. The frontend reads it with the Fetch API's `ReadableStream` reader, accumulating chunks and re-rendering the Markdown + math on every new token so equations and code blocks appear progressively as they stream in.

### Model Selection

The model dropdown is populated at startup from `g4f.models.ModelUtils.convert`, which reflects whatever models g4f currently supports. The selection is saved to `har_and_cookies/settings.json` via `POST /api/settings` whenever it changes, and restored on next launch via `GET /api/settings`.

---

## PDF Export & LaTeX

When you click **Export PDF** with a conversation open:

1. A native OS Save-As dialog opens (via `pywebview.windows[0].create_file_dialog`) pre-filled with a sanitised version of the chat title and the appropriate extension
2. If you confirm a path, `main.py`'s `Api.save_pdf()` method calls `server._build_latex_doc()` to convert the conversation to a complete `.tex` document
3. The markdown-to-LaTeX converter (`_md_to_latex`) processes each message:
   - Code fences and math blocks are extracted into placeholders first so they are never escaped
   - All four LaTeX math delimiter styles are preserved verbatim
   - Plain text is LaTeX-escaped and inline markdown (bold, italic, code, strikethrough) is converted
   - Headings, lists, blockquotes, and horizontal rules become proper LaTeX environments
4. The `.tex` file is compiled twice with `xelatex` (two passes ensure correct rendering for `tcolorbox` and `hyperref`)
5. The resulting PDF is copied directly to the path you chose

If no LaTeX compiler is found, the `.tex` source is saved instead. You can compile it manually:

```bash
xelatex your_chat.tex   # run twice for correct output
xelatex your_chat.tex
```

---

## Configuration & Data Storage

All runtime data lives in `har_and_cookies/` at the project root. This directory is created automatically on first run.

| File | Purpose |
|---|---|
| `conversations.json` | Full chat history for all sessions |
| `settings.json` | User preferences (currently: `last_model`) |
| `default.har` | Empty HAR file required by g4f's cookie system |

To **reset all data**, delete `har_and_cookies/conversations.json`. To **reset model preference**, delete `har_and_cookies/settings.json`.

---

## Troubleshooting

**App window doesn't open / crashes immediately**
- Make sure all pip packages are installed: `pip install flask flask-cors g4f pywebview`
- On Linux, install the WebKit system packages listed in the Requirements section

**Model list shows "Error connecting"**
- The Flask backend may still be starting up. Wait 2–3 seconds and reopen the app
- Check your internet connection — g4f requires network access to reach AI providers

**PDF export saves a `.tex` file instead of a PDF**
- No LaTeX compiler was found. Install TeX Live (see Requirements) and ensure `xelatex` is on your PATH
- Test with: `which xelatex` or `xelatex --version`
- The app searches common TeX Live paths automatically, but you can also add the TeX Live bin directory to your PATH: `export PATH="/usr/local/texlive/2024/bin/x86_64-linux:$PATH"`

**PDF export button shows an error**
- Check the terminal where you launched `python main.py` for a full traceback
- If the error mentions a LaTeX compilation failure, the last 3000 characters of the LaTeX log are printed to the terminal

**Equations not rendering in the chat window**
- The app supports `$$...$$`, `\[...\]` (display) and `$...$`, `\(...\)` (inline) delimiters
- Very long responses that time out mid-stream may have incomplete math — try regenerating

**Edited message doesn't rerun**
- Make sure the textarea is not empty before clicking Save & Rerun
- If the session was deleted from another window, reload the app

**Chat history not loading after restart**
- Check that `har_and_cookies/conversations.json` is valid JSON (not truncated)
- If the file is corrupt, rename it and restart — the app will start fresh