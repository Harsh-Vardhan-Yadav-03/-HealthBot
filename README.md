# HealthBot – Patient Education Demo

HealthBot is a local college project that finds health information, creates a
patient-friendly summary and quiz, and evaluates an answer. It uses React,
FastAPI, Gemini, and Tavily. It is for education only, not medical diagnosis or
treatment.

## Project overview

HealthBot demonstrates a source-grounded patient-education workflow:

1. A user enters a health topic.
2. The backend searches for relevant health sources with Tavily.
3. Gemini creates a plain-language educational summary from the retrieved
   information. The UI displays the available source links.
4. Gemini creates one comprehension question based on the summary.
5. After the user submits an answer, Gemini evaluates it and the UI displays
   feedback.

The React app calls the FastAPI backend; provider API keys stay in the backend
environment and are not configured in the frontend. The backend uses a
LangGraph workflow to run the search, summary, quiz, and evaluation stages.

### Main project areas

| Path | Purpose |
|---|---|
| `frontend/src/` | React user interface and backend API client |
| `backend/app/main.py` | FastAPI application, CORS, health, and readiness checks |
| `backend/app/routes/` | Session and workflow API endpoints |
| `backend/app/agents/` | LangGraph state, routing, workflow nodes, and prompts |
| `backend/app/services/` | Gemini, Tavily, and in-memory session services |
| `backend/app/schemas/` | Pydantic request schemas and validation |
| `backend/tests/` | Backend unit and API tests |
| `frontend/src/` | Frontend unit tests |
| `frontend/e2e/` | Playwright browser workflow tests |

### API workflow

All workflow endpoints are under `/api`. Session-specific requests require the
session bearer token returned when the session is created.

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/api/health` | Check whether the backend process responds |
| `GET` | `/api/ready` | Check whether provider keys are configured |
| `POST` | `/api/session/start` | Create a session; body: `{"topic":"..."}` |
| `POST` | `/api/session/{session_id}/search` | Search for sources |
| `POST` | `/api/session/{session_id}/summary` | Generate the summary |
| `POST` | `/api/session/{session_id}/quiz` | Generate a comprehension question |
| `POST` | `/api/session/{session_id}/evaluate` | Evaluate an answer; body: `{"answer":"..."}` |
| `POST` | `/api/session/{session_id}/restart` | Replace a session with a fresh topic |
| `DELETE` | `/api/session/{session_id}` | End and remove a session |

The frontend runs the search and summary after session creation. The user then
chooses when to generate the quiz and submit an answer.

In development, Vite proxies frontend `/api` requests to the backend at
`http://127.0.0.1:8000`. This keeps browser requests same-origin. For a frontend
hosted separately from the backend, set `VITE_API_URL` to the backend URL and
configure the backend's CORS allowed origins accordingly.

## Requirements

- Python 3.11
- Node.js 20+
- Gemini and Tavily API keys for live AI/search features

No Redis or Docker is required. Sessions are held in backend memory and clear
when the backend restarts. This is intentionally a single-process local demo;
session data is not persisted to disk.

## One-time setup (Windows PowerShell)

The commands use `C:\Users\KIIT\OneDrive\Desktop\Capstone\HealthBot`. Replace
that path if you keep the project elsewhere.

### Backend

```powershell
Set-Location "C:\Users\KIIT\OneDrive\Desktop\Capstone\HealthBot\backend"
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Create the local key file once and enter your own keys:

```powershell
if (-not (Test-Path .\config.env)) { Copy-Item .\config.env.example .\config.env }
code .\config.env
```

Keep the keys in `backend\config.env`; do not commit the file or place keys in
the frontend.

The file uses these settings:

```env
GEMINI_API_KEY=your_gemini_api_key
TAVILY_API_KEY=your_tavily_api_key
GEMINI_MODEL=gemini-3.5-flash
```

`GEMINI_MODEL` selects the Gemini model. Keep real key values private. The
backend readiness endpoint checks that both keys are present; it does not
validate them with provider requests.

### Frontend

In another PowerShell terminal:

```powershell
Set-Location "C:\Users\KIIT\OneDrive\Desktop\Capstone\HealthBot\frontend"
npm ci
```

## Run the project

Start the backend in one terminal:

```powershell
Set-Location "C:\Users\KIIT\OneDrive\Desktop\Capstone\HealthBot\backend"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Start the frontend in a second terminal:

```powershell
Set-Location "C:\Users\KIIT\OneDrive\Desktop\Capstone\HealthBot\frontend"
npm run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

Open <http://127.0.0.1:5173>. Backend API docs: <http://127.0.0.1:8000/docs>.
Keep both terminals open; press **Ctrl+C** in each to stop its server.

Check the backend:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/health
Invoke-RestMethod http://127.0.0.1:8000/api/ready
```

## Troubleshooting

- **Port 5173 is already in use:** The frontend is already running. Open
  <http://127.0.0.1:5173>, or stop the existing Vite terminal with **Ctrl+C**
  before starting it again.
- **Port 8000 is already in use:** Stop the existing backend terminal with
  **Ctrl+C** before restarting Uvicorn.
- **`/api/ready` returns 503:** Check that both provider keys are set in
  `backend\config.env`, then restart the backend. No Redis server is used.
- **The app cannot reach the backend:** Check
  <http://127.0.0.1:8000/api/health> and make sure both development servers are
  running. If you changed `frontend\vite.config.js`, restart Vite.
- **Search finds references but no summary appears:** Check the backend
  terminal output. The learning page keeps the references and provides a
  summary retry button. Summary, quiz, and answer evaluation all require Gemini.
- **`ModuleNotFoundError: app`:** Run Uvicorn from the `backend` directory as
  shown above.
- **Gemini returns 429:** Summary, quiz, and answer evaluation all use the
  configured Gemini quota. Check the account's usage and billing limits, then
  retry after the quota resets or use an account with available quota.

## Tests

Backend tests mock Gemini and Tavily:

```powershell
Set-Location "C:\Users\KIIT\OneDrive\Desktop\Capstone\HealthBot\backend"
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest tests -q --cov=app --cov-report=term-missing
```

Frontend tests:

```powershell
Set-Location "C:\Users\KIIT\OneDrive\Desktop\Capstone\HealthBot\frontend"
npm run test:coverage
```

Optional browser end-to-end tests (install Chromium once):

```powershell
Set-Location "C:\Users\KIIT\OneDrive\Desktop\Capstone\HealthBot\frontend"
npx playwright install chromium
npm run test:e2e
```

The Playwright configuration starts a deterministic mock backend and the Vite
frontend. These tests do not call Gemini or Tavily. Failure screenshots and
traces are saved under `frontend\test-results`; the HTML report is saved under
`frontend\playwright-report`.

Do not enter patient names or other identifying information. HealthBot provides
education only and is not a substitute for professional medical care.
