import os
import io
import json
import base64
import logging
import tempfile

import requests as http_requests
import PyPDF2
import docx
import fitz  # PyMuPDF

from flask import Flask, request, jsonify, send_file, Response, render_template
from flask_cors import CORS
from openai import OpenAI
from fpdf import FPDF

# ─────────────────────────────────────────────
# 🔧 CONFIGURATION
# ─────────────────────────────────────────────
class Config:
    MAX_CONTENT_LENGTH = 10 * 1024 * 1024  # 10 MB
    TEXT_MODEL = "abacusai/dracarys-llama-3.1-70b-instruct"
    VISION_MODEL = "moonshotai/kimi-k2.5"
    NEMOTRON_MODEL = "nvidia/llama-3.3-nemotron-super-49b-v1.5"

app = Flask(__name__)
app.config.from_object(Config)
CORS(app)

logging.basicConfig(level=logging.INFO)

# ─────────────────────────────────────────────
# 🔑 CLIENTS (ENV VARIABLES ONLY)
# ─────────────────────────────────────────────
text_client = OpenAI(
    base_url="https://integrate.api.nvidia.com/v1",
    api_key=os.getenv("TEXT_API_KEY")
)

nemotron_client = OpenAI(
    base_url="https://integrate.api.nvidia.com/v1",
    api_key=os.getenv("NEMOTRON_API_KEY")
)

KIMI_API_KEY = os.getenv("KIMI_API_KEY")
KIMI_API_URL = "https://integrate.api.nvidia.com/v1/chat/completions"

# ─────────────────────────────────────────────
# 📦 CONSTANTS
# ─────────────────────────────────────────────
TEXT_EXTS = {'txt'}
DOC_EXTS = {'pdf', 'docx'}
IMAGE_EXTS = {'png', 'jpg', 'jpeg', 'gif', 'webp'}
VIDEO_EXTS = {'mp4', 'webm'}
ALL_MEDIA_EXTS = IMAGE_EXTS | VIDEO_EXTS

VALID_MODES = {'summarize', 'notes', 'flowchart', 'exam'}

MIME_MAP = {
    'png': 'image/png', 'jpg': 'image/jpeg', 'jpeg': 'image/jpeg',
    'gif': 'image/gif', 'webp': 'image/webp',
    'mp4': 'video/mp4', 'webm': 'video/webm',
}

# ─────────────────────────────────────────────
# 📄 FILE PROCESSING HELPERS
# ─────────────────────────────────────────────
def process_text(file):
    return file.read().decode('utf-8') + '\n'

def process_docx(file):
    doc = docx.Document(file)
    return '\n'.join(p.text for p in doc.paragraphs) + '\n'

def process_pdf(file):
    reader = PyPDF2.PdfReader(file)
    text = ''.join(page.extract_text() or '' for page in reader.pages)
    return text

def pdf_to_images(file):
    file.seek(0)
    pdf_bytes = file.read()
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")

    media = []
    for i in range(min(len(doc), 20)):
        pix = doc[i].get_pixmap(dpi=150)
        b64 = base64.b64encode(pix.tobytes("png")).decode('utf-8')
        media.append({
            "type": "image_url",
            "image_url": {"url": f"data:image/png;base64,{b64}"}
        })
    return media

def process_media(file, ext):
    raw = file.read()
    b64 = base64.b64encode(raw).decode('utf-8')
    mime = MIME_MAP.get(ext, 'application/octet-stream')
    return {
        "type": "image_url",
        "image_url": {"url": f"data:{mime};base64,{b64}"}
    }

# ─────────────────────────────────────────────
# 🔁 STREAM HELPERS
# ─────────────────────────────────────────────
def safe_stream_openai(client, **kwargs):
    try:
        completion = client.chat.completions.create(stream=True, **kwargs)
        for chunk in completion:
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta
            if hasattr(delta, "content") and delta.content:
                yield delta.content
    except Exception as e:
        logging.error(str(e))
        yield f"\n\n[Error: {str(e)}]"

# ─────────────────────────────────────────────
# 🧠 MODEL ROUTERS
# ─────────────────────────────────────────────
def stream_text(text):
    return safe_stream_openai(
        text_client,
        model=Config.TEXT_MODEL,
        messages=[{"role": "user", "content": text}],
        max_tokens=1024
    )

def stream_nemotron(text, system_prompt):
    return safe_stream_openai(
        nemotron_client,
        model=Config.NEMOTRON_MODEL,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": text}
        ],
        max_tokens=4096
    )

def stream_kimi(text, media_parts):
    headers = {
        "Authorization": f"Bearer {KIMI_API_KEY}",
        "Accept": "text/event-stream",
        "Content-Type": "application/json",
    }

    payload = {
        "model": Config.VISION_MODEL,
        "messages": [{"role": "user", "content": [{"type": "text", "text": text}] + media_parts}],
        "stream": True,
        "max_tokens": 4096
    }

    try:
        response = http_requests.post(
            KIMI_API_URL, headers=headers, json=payload,
            stream=True, timeout=120
        )

        for line in response.iter_lines():
            if not line:
                continue
            decoded = line.decode('utf-8')

            if decoded.startswith('data: '):
                data_str = decoded[6:]
                if data_str.strip() == '[DONE]':
                    break
                try:
                    chunk = json.loads(data_str)
                    delta = chunk.get('choices', [{}])[0].get('delta', {})
                    if 'content' in delta:
                        yield delta['content']
                except:
                    continue

    except Exception as e:
        yield f"\n\n[Error: {str(e)}]"

# ─────────────────────────────────────────────
# 🌐 ROUTES
# ─────────────────────────────────────────────
@app.route('/')
def home():
    return render_template('index.html')

@app.route('/summarize', methods=['POST'])
def summarize():
    try:
        text_content = ''
        media_parts = []

        files = request.files.getlist('files') + request.files.getlist('file')

        for file in files:
            if not file.filename:
                continue

            ext = file.filename.rsplit('.', 1)[-1].lower()

            if ext in TEXT_EXTS:
                text_content += process_text(file)

            elif ext == 'pdf':
                text = process_pdf(file)
                if text.strip():
                    text_content += text
                else:
                    media_parts.extend(pdf_to_images(file))

            elif ext == 'docx':
                text_content += process_docx(file)

            elif ext in ALL_MEDIA_EXTS:
                media_parts.append(process_media(file, ext))

            else:
                return jsonify({"error": f"Unsupported file type: {ext}"}), 400

        if not text_content:
            text_content = request.form.get('text', '')

        if not text_content and not media_parts:
            return jsonify({"error": "No input provided"}), 400

        mode = request.form.get('mode', 'summarize').lower()

        if mode not in VALID_MODES:
            return jsonify({"error": "Invalid mode"}), 400

        if media_parts:
            return Response(stream_kimi(text_content, media_parts), mimetype='text/plain')

        return Response(stream_text(text_content), mimetype='text/plain')

    except Exception as e:
        logging.error(str(e))
        return jsonify({"error": "Internal server error"}), 500

# ─────────────────────────────────────────────
# 📤 EXPORT ROUTES
# ─────────────────────────────────────────────
@app.route('/export_docx', methods=['POST'])
def export_docx():
    text = request.json.get('text', '')

    doc = docx.Document()
    doc.add_heading('AI Output', 0)
    doc.add_paragraph(text)

    stream = io.BytesIO()
    doc.save(stream)
    stream.seek(0)

    return send_file(stream, as_attachment=True, download_name='output.docx')

@app.route('/export_pdf', methods=['POST'])
def export_pdf():
    text = request.json.get('text', '')

    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=11)

    pdf.multi_cell(0, 6, text)

    stream = io.BytesIO(pdf.output())
    stream.seek(0)

    return send_file(stream, as_attachment=True, download_name='output.pdf')

# ─────────────────────────────────────────────
# ▶ RUN
# ─────────────────────────────────────────────
if __name__ == '__main__':
    debug = os.getenv("FLASK_DEBUG", "false").lower() == "true"
    app.run(debug=debug, port=5000)