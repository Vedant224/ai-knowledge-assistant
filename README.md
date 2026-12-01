# AI Knowledge Assistant

A local-first AI Knowledge Assistant MVP combining **PDF/TXT document RAG**, **natural-language task creation**, and **live date/time lookup** via a FastAPI + LangGraph + Gemini + ChromaDB + stdio MCP backend and a single-screen Expo React Native mobile app.

---

## Live Demo & Deployment

- **Live Backend API (Swagger):** https://ai-knowledge-assistant-frv7.onrender.com/docs
- **Android APK Download (GitHub Releases):** https://github.com/Vedant224/ai-knowledge-assistant/releases/tag/v1
- **Note:** Render's free tier takes ~60s to wake up after idle time and resets ephemeral storage (`backend/chroma/` and `backend/tasks.db`) on restart — upload `sample_docs/hr_policy.txt` first before testing RAG queries.

<img src="docs/demo.jpg" width="320" alt="AI Knowledge Assistant mobile demo" />

---

## Tech Stack

- **Backend (`/backend`)**: Python 3.14, FastAPI, Uvicorn, Pydantic, `google-genai`, LangGraph, ChromaDB, `pypdf`, MCP Python SDK v2 (`MCPServer` + `stdio_client`/`ClientSession`), SQLite, `pytest`
- **Mobile (`/mobile`)**: Expo SDK 58, React Native, TypeScript, `expo-document-picker`, `expo-build-properties`, `react-native-safe-area-context`
- **Sample Data (`/sample_docs`)**: `hr_policy.txt` for end-to-end RAG verification

---

## Architecture Flow

```text
Mobile App (Expo RN / TS)
    |  HTTP over LAN (EXPO_PUBLIC_API_URL)
    v
FastAPI Backend (/upload, /documents, /chat)
    ├── Ingestion ──> pypdf / UTF-8 -> 1000-char chunks -> Gemini Embeddings -> ChromaDB (backend/chroma/)
    └── LangGraph Agent (backend/agent/)
            └── router (Gemini) ──> one of:
                  ├── rag          ──> ChromaDB top-k similarity search + grounded Gemini answer
                  ├── create_task  ──> Gemini JSON date extraction -> stdio MCP create_task -> SQLite (backend/tasks.db)
                  ├── get_datetime ──> stdio MCP get_current_datetime
                  └── general      ──> Gemini direct response
```

On startup, the FastAPI `lifespan` validates `GEMINI_API_KEY`, launches `backend/mcp_server.py` as a child subprocess over `stdio` (`cwd=backend/`), and injects the persistent `MCPClient` session into `build_graph(mcp_client)`.

---

## Repository Layout

```text
ai-knowledge-assistant/
├── backend/
│   ├── agent/
│   │   ├── graph.py         # LangGraph StateGraph & build_graph(mcp_client)
│   │   ├── nodes.py         # rag, create_task, get_datetime, general nodes
│   │   └── router.py        # Gemini route classifier & resolve_route()
│   ├── tests/
│   │   └── test_core.py     # Offline unit tests (chunk_text, resolve_route)
│   ├── config.py            # .env loader, model defaults, backend-relative paths
│   ├── gemini.py            # Lazy google-genai wrapper (embed batches <=100, generate)
│   ├── ingestion.py         # PDF/TXT extraction, chunking, embedding, indexing
│   ├── main.py              # FastAPI app, CORS, lifespan, /upload, /documents, /chat
│   ├── mcp_client.py        # Async stdio MCP ClientSession wrapper
│   ├── mcp_server.py        # MCPServer (stdio) exposing create_task & get_current_datetime
│   ├── models.py            # Pydantic request/response schemas
│   ├── tasks_db.py          # SQLite persistence for tasks
│   ├── vectorstore.py       # Persistent ChromaDB client (embedding_function=None)
│   ├── requirements.txt
│   └── .env.example
├── mobile/
│   ├── App.tsx              # Single-screen document upload + chat UI
│   ├── app.json             # Android package & expo-build-properties (cleartext HTTP)
│   ├── eas.json             # EAS Build preview APK profile
│   ├── package.json
│   └── .env.example
└── sample_docs/
    └── hr_policy.txt        # Reusable HR policy document for demo tests
```

---

## Local Setup

### 1. Backend Setup (`/backend`)

Create a virtual environment, install dependencies, and configure your environment file:

```powershell
cd backend
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env
```

Edit `backend/.env` and set your Gemini API key:

```env
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_CHAT_MODEL=gemini-flash-lite-latest
GEMINI_EMBED_MODEL=gemini-embedding-001
```

Run the offline unit tests (no API key required):

```powershell
.\venv\Scripts\pytest.exe -v tests
```

Start the FastAPI backend bound to all network interfaces so your phone can reach it over Wi-Fi:

```powershell
.\venv\Scripts\python.exe -m uvicorn main:app --host 0.0.0.0 --port 8000
```

Interactive Swagger docs are available locally at `http://localhost:8000/docs`.

---

### 2. Find Your Laptop Wi-Fi IP & Check Windows Firewall

1. Open a terminal on Windows and run:
   ```powershell
   ipconfig
   ```
2. Find the **IPv4 Address** under **Wireless LAN adapter Wi-Fi** (for example, `192.168.1.10`).
3. Make sure your phone and laptop are connected to the **same Wi-Fi network**.
4. **Firewall note for port `8000`:** Allow inbound TCP traffic on port `8000` in Windows Defender Firewall when prompted (or add an inbound rule for port `8000` on Private networks). If you run a VPN or tunnel such as Cloudflare WARP, pause it during LAN testing if requests from your phone time out.

---

### 3. Mobile Setup (`/mobile`)

In a second terminal:

```powershell
cd mobile
npm install
copy .env.example .env
```

Edit `mobile/.env` and set `EXPO_PUBLIC_API_URL` to your laptop's Wi-Fi IPv4 address:

```env
EXPO_PUBLIC_API_URL=http://<LAPTOP_WIFI_IP>:8000
```

Start Expo Go:

```powershell
npx expo start
```

Scan the QR code with the **Expo Go** app on Android (or Camera on iOS).

---

## Demo Scenarios

1. **Upload the sample document:**
   Tap **Upload PDF/TXT** and select `sample_docs/hr_policy.txt` (copy it onto your phone first). Once uploaded, `hr_policy.txt` appears under `Docs:` in the header.
2. **Scenario 1 — RAG Answering (`route: "rag"`):**
   - Ask: `"What is our company's annual leave policy?"`
   - **Expected:** `Route: rag`, `Sources: hr_policy.txt`, grounded answer summarizing 25 paid annual leave days and 5-day carryover.
   - **Negative check:** Ask `"What is our company's pet insurance policy?"` -> `Route: rag`, answer `"not found in documents"`, no sources shown (`sources: []`).
3. **Scenario 2 — Task Creation via MCP (`route: "create_task"`):**
   - Ask: `"Create a task to review the annual leave policy tomorrow."`
   - **Expected:** `Route: create_task`, resolves `"tomorrow"` relative to today's local date, saves the task to `backend/tasks.db` via MCP `create_task`, and displays the `Tool: create_task` badge with `{id, title, due_date}`.
4. **Scenario 3 — Live Date & Time via MCP (`route: "get_datetime"`):**
   - Ask: `"What is the current date and time?"`
   - **Expected:** `Route: get_datetime`, calls MCP `get_current_datetime`, and displays the `Tool: get_current_datetime` badge with the current local ISO 8601 `datetime`.

*(General knowledge questions such as `"Why is the sky blue?"` fall back to `route: "general"` with empty sources.)*

---

## Building an Android APK (EAS Build)

Because `mobile/.env` is gitignored and not uploaded to EAS Build, `mobile/eas.json` holds `EXPO_PUBLIC_API_URL` inside the `preview` profile, and `mobile/app.json` configures `expo-build-properties` with `android.usesCleartextTraffic: true` so the release APK can talk to your local `http://` LAN backend.

1. Set `build.preview.env.EXPO_PUBLIC_API_URL` in `mobile/eas.json` to your backend URL (currently `https://ai-knowledge-assistant-frv7.onrender.com`, or `http://<YOUR_WIFI_IP>:8000` for local LAN).
2. Trigger the APK build from `/mobile`:
   ```powershell
   cd mobile
   npx eas-cli@latest build -p android --profile preview
   ```
   *(Or `eas build -p android --profile preview` if `eas-cli` is installed globally.)*
3. Install the generated `.apk` on your Android device and repeat the three demo scenarios while the local backend is running.

---

## Optional Deployment Note (Render)

This project is designed for local execution. If you optionally want a public HTTPS URL instead of a LAN IP, you can deploy `/backend` to **Render** as a Python Web Service with start command `uvicorn main:app --host 0.0.0.0 --port $PORT` and `GEMINI_API_KEY` set in Render's environment variables, then point `EXPO_PUBLIC_API_URL` to the Render URL. Note that Render's ephemeral filesystem does not persist `chroma/` or `tasks.db` across restarts unless you attach a persistent disk.
