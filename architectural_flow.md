Here is the fully adapted and updated `architecture_flow.md` configuration specifically designed for your new modular code structure.

This version reflects your cleaner architecture, environment-driven security setups, distinct helper utilities (`pdf_to_images()`, `process_docx()`, etc.), safe client configuration patterns, and direct endpoint bindings.

```markdown
# 🏗️ DOCUSUM — Architecture Flow & Technical Deep-Dive (Modular Engine)

## Project Overview

**DOCUSUM** is a multimodal AI document synthesizer featuring a production-ready **Flask** backend framework and a **React + Vite + TypeScript** frontend consumer. This version implements robust configuration separation, isolated helper utilities for processing multi-format inputs, error-resilient exception streaming wrapper abstractions, and strictly uses environment variables for infrastructure security credentials.

The platform routes user inputs across **three high-performance, NVIDIA-hosted AI models** based on payload properties and requested modes, yielding live real-time token sequences directly down to client browsers.

---

## High-Level Architecture

```mermaid
graph TB
    subgraph Frontend["🖥️ Frontend (React + Vite)"]
        UI["Neobrutalist UI<br/>ruixen-moon-chat.tsx"]
        JS["React State + Fetch API<br/>(FormData + ReadableStream)"]
        MD["React Markdown<br/>+ Mermaid.js"]
    end

    subgraph Backend["⚙️ Flask Backend (app.py)"]
        Router["Input Router<br/>/summarize endpoint"]
        
        subgraph Helpers["📄 File Processing Helpers"]
            PT["process_text()"]
            PD["process_docx()"]
            PP["process_pdf()"]
            P2I["pdf_to_images()<br/>(PyMuPDF Fallback)"]
            PM["process_media()"]
        end

        subgraph Pipelines["🧠 Streaming Engine"]
            SO["safe_stream_openai()"]
            ST["stream_text()<br/>(Dracarys)"]
            SN["stream_nemotron()"]
            SK["stream_kimi()<br/>(Raw HTTP SSE)"]
        end

        EX["Export Engine<br/>/export_docx<br/>/export_pdf"]
    end

    subgraph NVIDIA["☁️ NVIDIA NIM API Cloud"]
        M1["Dracarys LLaMA 3.1 70B<br/>(Text Summarization)"]
        M2["Kimi K2.5<br/>(Vision + Thinking)"]
        M3["Nemotron Super 49B v1.5<br/>(Notes / Flowchart / Exam)"]
    end

    UI -->|"User Input<br/>(text + files + mode)"| JS
    JS -->|"POST /summarize<br/>(multipart/form-data)"| Router
    Router --> Helpers
    
    Helpers -->|"Extracted Text Payload"| ST
    Helpers -->|"Extracted Base64 Visual Assets"| SK
    
    ST -->|"Triggers Wrapper"| SO
    SN -->|"Triggers Wrapper"| SO
    
    SO -->|"OpenAI SDK Stream"| M1
    SO -->|"OpenAI SDK Stream"| M3
    SK -->|"Raw HTTP chunks"| M2

    M1 -->|"Token Stream"| SO
    M3 -->|"Token Stream"| SO
    M2 -->|"SSE Chunk Payload"| SK

    SO -->|"Generator yield"| Router
    SK -->|"Generator yield"| Router
    Router -->|"Chunked Transfer HTTP<br/>text/plain"| JS
    JS -->|"Parsed Render Output"| MD
    MD --> UI

```

---

## End-to-End Data Flow

### Step-by-Step Request Lifecycle

```mermaid
sequenceDiagram
    participant U as 👤 User
    participant FE as 🖥️ React Frontend
    participant BE as ⚙️ Flask Server
    participant NV as ☁️ NVIDIA NIM API

    U->>FE: Inserts unstructured text / attaches documents
    U->>FE: Selects operational mode (Summarize / Notes / Flowchart / Exam)
    FE->>FE: Toggle UI "Thinking..." processing indicators
    FE->>BE: POST /summarize (FormData: files, fallback text text, and mode type)
    BE->>BE: Read files list & look up trailing extension maps

    alt Plain Text (.txt)
        BE->>BE: process_text() -> Decode UTF-8 string payload
    else Word Document (.docx)
        BE->>BE: process_docx() -> Extract paragraph nodes natively via python-docx
    else PDF Document (.pdf)
        BE->>BE: process_pdf() -> Parse characters using PyPDF2
        critical Scanned / Vector PDF Check
            BE->>BE: Is character count empty?
            BE->>BE: pdf_to_images() -> Render up to 20 canvas targets at 150 DPI via PyMuPDF
        end
    else Media Assets (.png, .jpg, .jpeg, .gif, .webp, .mp4, .webm)
        BE->>BE: process_media() -> Extract stream & establish Base64 Data URI strings
    end

    alt Visual Media Elements Present (media_parts > 0)
        BE->>NV: HTTP POST (stream=True) -> Kimi K2.5 Client Payload Array
        loop Iterative line evaluation loops
            NV-->>BE: SSE Data Boundary: Chunk Element Content
            BE-->>FE: Stream yields raw token content
            FE->>FE: Continuously append strings & resolve Markdown layers
        end
    else Pure Text Synthesizing Engine
        BE->>NV: OpenAI Client Wrapper -> Dracarys 70B (max_tokens=1024)
        loop safe_stream_openai() generator loop
            NV-->>BE: Delta object parsing iteration
            BE-->>FE: Stream yields delta slice content strings
            FE->>FE: Live component text mutation
        end
    end

    FE->>FE: Toggle status UI as "Done ✓"
    U->>FE: (Optional) Dispatch request for DOCX / PDF Binary Compilation

```

---

## Core Infrastructure & Components

### 1. ⚙️ Secure Configuration & Client State Management

The architecture isolates server settings from the application stack via an immutable `Config` container object, enforcing environment boundary encapsulation. No sensitive tokens are hardcoded within files.

```
                  ┌─────────────────────────────────┐
                  │   System Environment Context    │
                  └────────────────┬────────────────┘
                                   │
         ┌─────────────────────────┼─────────────────────────┐
         ▼                         ▼                         ▼
  TEXT_API_KEY              NEMOTRON_API_KEY            KIMI_API_KEY
         │                         │                         │
         ▼                         ▼                         ▼
┌─────────────────┐       ┌─────────────────┐       ┌─────────────────┐
│ text_client     │       │ nemotron_client │       │ KIMI_API_URL    │
│ (OpenAI SDK)    │       │ (OpenAI SDK)    │       │ (Raw HTTP Node) │
└─────────────────┘       └─────────────────┘       └─────────────────┘

```

---

### 2. 📥 Input Routing Matrix & Pipeline Workers

Input streams pass through strict size restriction layers capped safely by `MAX_CONTENT_LENGTH = 10MB` and are parsed deterministically across localized worker nodes:

| Handler Routine | Input Target Profile | Processing Logic Overview | Fallback Logic Paths |
| --- | --- | --- | --- |
| `process_text()` | `.txt` files | Decodes memory arrays via string `utf-8` patterns. | Standard pass-through |
| `process_docx()` | `.docx` vectors | Extracts text lines sequentially iterating over element arrays. | Appends breaks |
| `process_pdf()` | Target text `.pdf` | Extracts internal vector layer components via `PyPDF2`. | Switches to `pdf_to_images()` if text is empty |
| `pdf_to_images()` | Image/Scanned `.pdf` | Renders the initial 20 document canvases to 150 DPI blocks via `PyMuPDF`. | Formats as Base64 Data URIs |
| `process_media()` | Visual layout `.png`, `.jpg`, `.jpeg`, `.gif`, `.webp`, `.mp4`, `.webm` | Reads binary elements into highly encapsulated Base64 visual tokens. | Maps explicit target MIME mappings |

---

### 3. 🧠 LLM Routing Profiles

```mermaid
graph TD
    Input["Incoming Request Payload<br/>(/summarize)"] --> Validation{"Are visual media components<br/>or rendered images present?"}
    
    Validation -->|"Yes (Images/Video/Scanned PDFs)"| KimiRoute["🌙 Kimi K2.5 Engine"]
    Validation -->|"No (Clean Raw Text Vectors)"| TextRoute["🐉 Dracarys 70B Engine"]

    KimiRoute --> KimiExecution["Invokes raw requests.post HTTP session<br/>Handling stream=True chunks at 120s timeouts"]
    TextRoute --> TextExecution["Invokes safe_stream_openai Wrapper<br/>Restricts output footprint via max_tokens=1024"]

    KimiExecution --> Output["Continuous Stream Delivery to Client UI"]
    TextExecution --> Output

```

#### Engine Profile A: Dracarys LLaMA 3.1 70B Instruct

* **Model ID Target:** `abacusai/dracarys-llama-3.1-70b-instruct`
* **Operational Scope:** Default processing layer for textual queries.
* **Context Restrictions:** Constrained safely at `max_tokens=1024` for optimized, concise summaries.

#### Engine Profile B: Kimi K2.5 Vision (Moonshot AI)

* **Model ID Target:** `moonshotai/kimi-k2.5`
* **Operational Scope:** Visual comprehension, handling scanned layouts, charts, user-uploaded pictures, and short videos.
* **Context Restrictions:** `max_tokens=4096`, 120-second connection persistence limits, and direct chunk processing loops.

#### Engine Profile C: Nemotron Super 49B v1.5

* **Model ID Target:** `nvidia/llama-3.3-nemotron-super-49b-v1.5`
* **Operational Scope:** Structured educational artifacts (Notes synthesis, Markdown Q&A compilations, and structural diagrams).
* **Context Restrictions:** `max_tokens=4096`.

---

### 4. 🌊 Resilient Streaming Architecture (`safe_stream_openai`)

To prevent runtime streaming crashes from breaking the browser connection, the app uses an isolated generator function wrapper. If an error occurs midway through a stream, it is intercepted, written to internal backend logging servers, and cleanly sent to the frontend user interface inside inline warning notifications.

```
[API Token Stream] ──► Try Parsing Choices ──► Has Content Delta? ──► Yield Token to Browser
                             │
                     (If Exception Thrown)
                             │
                             ▼
                    [Catch and Log Error] ──► Yield "[Error: Details]" ──► Clean Stream Closure

```

---

### 5. 📤 Document Compilation & Export Pipeline

Binary export transformations take place in memory without persisting data fragments onto server hard drives, protecting user privacy:

```mermaid
graph LR
    subgraph Word Generation ["DOCX Processing"]
        D1["POST /export_docx<br/>(JSON Target Text)"] --> D2["Instantiate docx.Document"]
        D2 --> D3["Append Paragraph Nodes"]
        D3 --> D4["Write to io.BytesIO Object"]
        D4 --> D5["send_file() as attachment"]
    end

    subgraph PDF Generation ["PDF Processing"]
        P1["POST /export_pdf<br/>(JSON Target Text)"] --> P2["Instantiate FPDF Engine"]
        P2 --> P3["Set Font to Helvetica"]
        P3 --> P4["Execute multi_cell wrapping"]
        P4 --> P5["Stream to io.BytesIO Buffer"]
        P5 --> P6["send_file() as attachment"]
    end

```

---

## Technical Stack Reference

* **Core Platform Engine:** Flask 3.x (with integrated `Flask-CORS` layer middleware)
* **Visual Document Extraction Engine:** PyMuPDF (v1.24+) & PyPDF2
* **Structured Writing Synthesizer:** Python-Docx
* **Vector Canvas Drawing Matrix:** FPDF2
* **API Delivery Medium:** OpenAI Platform Python SDK & raw HTTP `requests` connection streaming.

---

## System Configurations

| Operational Metric | Enforced Specification Boundary |
| --- | --- |
| **Max Payload Footprint** | `10 Megabytes` structural file size threshold caps. |
| **Connection Timeout Caps** | `120 seconds` strict response limits across raw HTTP visual sessions. |
| **Response Content Type** | `text/plain` or `application/json` boundaries depending on structural health. |
| **Client-Side Cross Origin Access** | Explicit global execution handling via `CORS(app)`. |
| **System Debugging Deployments** | Driven securely by the `FLASK_DEBUG` system environment profile variables. |

```

```