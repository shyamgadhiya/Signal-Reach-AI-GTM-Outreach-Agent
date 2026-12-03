# SignalReach — Multi-Agent B2B GTM Outreach Studio

Multi-agent B2B outreach automation orchestrated with **LangChain** and **LangGraph**, paired with a **FastAPI** SSE streaming backend and a **React + TypeScript + Tailwind CSS** studio frontend.

## Key Capabilities

- **4 Specialized LangGraph Agents:**
  - `company_finder_agent` — discovers `1–10` high-fit target companies from ICP & offering criteria.
  - `contact_finder_agent` — finds `2–3` decision makers per company (Founder's Office, GTM/Sales leadership, Partnerships/BD, Product Marketing) with verified or pattern-inferred emails (`inferred: true`).
  - `research_agent` — gathers `2–4` personalization signals per company from their website and Reddit discussions.
  - `email_writer_agent` — drafts tailored outreach copy in selectable styles (`professional`, `casual`, `direct`, `consultative`, or custom tone).
- **Dual Provider Failover:**
  - **LLM:** Google Gemini primary (`ChatGoogleGenerativeAI`) → Groq fallback (`ChatGroq`).
  - **Search:** Exa primary → Tavily fallback across web, domain, and Reddit queries.
- **Centralized Agent Configuration:** All agent prompts, persona targets, temperature, tool budgets, and email styles live in [src/gtm_agent/config/agents_config.py](src/gtm_agent/config/agents_config.py).
- **Guardrails & Rate Limiting:** Sliding-window rate limiters (search, LLM, and HTTP API), prompt-injection/input sanitization, context caps, HTML-entity unescaping, and output validation in [src/gtm_agent/guardrails.py](src/gtm_agent/guardrails.py).
- **Real-Time Telemetry UI:** FastAPI SSE endpoint (`POST /api/v1/outreach/stream`) streams active agent transitions, progress (`0–100%`), and provider logs live into the React studio.

## Project Structure

```text
├── main.py                              # CLI entrypoint
├── requirements.txt                     # Python dependencies
├── pyproject.toml                       # Package & pytest config
├── .env.example                         # Environment variable template
├── src/gtm_agent/
│   ├── api.py                           # FastAPI REST + SSE streaming endpoints
│   ├── graph.py                         # LangGraph parallel orchestration & SSE streamer
│   ├── guardrails.py                    # Rate limiting, input/output guardrails
│   ├── llm.py                           # Gemini -> Groq structured LLM fallback
│   ├── schemas.py                       # Pydantic models & OutreachState
│   ├── config/
│   │   ├── settings.py                  # Runtime env settings
│   │   └── agents_config.py             # Centralized prompts, styles, tool budgets
│   ├── tools/
│   │   └── search.py                    # Exa -> Tavily search client & tools
│   └── agents/
│       ├── base.py                      # Shared LangGraph search->synthesize runner
│       ├── company_finder.py
│       ├── contact_finder.py
│       ├── research.py
│       └── email_writer.py
├── frontend/                            # React + TypeScript + Vite + Tailwind v4 UI
└── tests/                               # Pytest unit & integration suite
```

## Quick Start

### 1. Backend Setup
```powershell
python -m venv venv
.\venv\Scripts\pip.exe install -r requirements.txt
copy .env.example .env
# Add GOOGLE_API_KEY, GROQ_API_KEY, EXA_API_KEY, TAVILY_API_KEY in .env
```

Run the FastAPI server (`http://127.0.0.1:8000/docs`):
```powershell
.\venv\Scripts\uvicorn.exe --app-dir src gtm_agent.api:app --reload
```

Or run via CLI:
```powershell
.\venv\Scripts\python.exe main.py --target "Series A B2B SaaS" --offering "AI GTM automation" --max-companies 3 --style direct --format markdown
```

### 2. Frontend Setup
```powershell
npm --prefix frontend install
npm --prefix frontend run dev
```
Open `http://localhost:5173`.

### 3. Tests & Build
```powershell
.\venv\Scripts\python.exe -m pytest -v
npm --prefix frontend run build
```

## Deploy to Production (Render + Vercel)

### 1. Deploy Backend on Render
1. Push this repo to GitHub (already includes [render.yaml](render.yaml)).
2. In Render Dashboard, click **New +** → **Blueprint** (or **Web Service**) and select `shyamgadhiya/Signal-Reach-AI-GTM-Outreach-Agent`.
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `uvicorn --app-dir src gtm_agent.api:app --host 0.0.0.0 --port $PORT`
   - **Health Check Path:** `/health`
3. Add Environment Variables in Render:
   - `GOOGLE_API_KEY`, `GROQ_API_KEY`, `EXA_API_KEY`, `TAVILY_API_KEY`
   - `CORS_ORIGINS` = your Vercel production URL (e.g. `https://your-project.vercel.app`) — or `CORS_ORIGIN_REGEX` = `^https://.*\.vercel\.app$` for Vercel preview deployments too.
4. Copy your Render URL (e.g. `https://signalreach-gtm-api.onrender.com`).

### 2. Deploy Frontend on Vercel
1. In Vercel Dashboard, click **Add New...** → **Project** and import the same GitHub repository.
2. Set **Root Directory** to `frontend` (Vercel reads [frontend/vercel.json](frontend/vercel.json) automatically).
3. Add Environment Variable in Vercel:
   - `VITE_API_BASE_URL` = `https://signalreach-gtm-api.onrender.com` (no trailing slash).
4. Click **Deploy**.

### 4. LangSmith Tracing & Evaluation
Enable live tracing by setting in `.env` (or Render Environment Variables):
```env
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=your-langsmith-api-key
LANGSMITH_PROJECT=signalreach-gtm
```

Run offline deterministic evaluators or upload an evaluation experiment to LangSmith:
```powershell
.\venv\Scripts\python.exe evals/run_eval.py --mode local --limit 2
.\venv\Scripts\python.exe evals/run_eval.py --mode langsmith --llm-judge
```
