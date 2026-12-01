# Nexus AI Voice SDR Engine (`voice_engine/`)

---

## Executive Summary (Quick Read)

`voice_engine/` is the multi-tenant, real-time AI Voice Calling Engine for **Nexus AI SDR**. It runs inside the existing Nexus repository and integrates directly with the FastAPI backend, Supabase PostgreSQL (with Row-Level Security), Redis, Celery workers, and Next.js dashboard.

### What It Does
- **Multi-Tenant Agent Runtime:** One shared voice runtime executes inbound and outbound sales calls for multiple independent organizations with strict tenant isolation (`organization_id` scoped in Postgres RLS, repositories, Redis keys, and signed WebSocket tokens).
- **Real-Time Voice Pipeline:** Streams bidirectional audio through **VAD & Barge-in** → **STT** (Deepgram / Sandbox) → **Tenant RAG + Policy Guard** → **Streaming LLM** (Gemini / OpenAI / Sandbox) → **TTS** (ElevenLabs / Cartesia / Sandbox).
- **Multilingual Conversations:** Supports **English (`en`)**, **Hindi (`hi`)**, and **Hinglish (`hinglish`)** with mid-call language switching.
- **Safe Server-Side Tools:** Agents can search products, validate approved prices/discounts, check Google Calendar availability, book meetings, qualify leads, request human transfer, and process immediate opt-outs.
- **Ethical & Compliant by Default:** Outbound PSTN calling is disabled by default (`VOICE_OUTBOUND_ENABLED=false`) and gated by consent verification, DNC/suppression checks, local timezone calling windows, frequency limits, AI/recording disclosures, and a global emergency kill switch.
- **Post-Call Intelligence:** After hangup, a Celery background task generates call summaries, sentiment, objections, dispositions, and voice usage metering.

### Quick Start (Local Sandbox & Tests)
```bash
# Run all voice_engine unit & cross-tenant integration tests
PYTHONPATH=.:backend backend/.venv/bin/pytest voice_engine/tests -v

# Start FastAPI backend (includes /api/v1/voice/* and /api/v1/admin/voice/*)
cd backend && .venv/bin/uvicorn app.main:app --port 8001 --host 127.0.0.1

# Start Next.js frontend (Voice SDR UI at http://localhost:3000/voice)
cd frontend && npm run dev -- -p 3000
```

---

## 1. Directory & Module Structure

```text
voice_engine/
├── __init__.py
├── config.py                       # VoiceEngineSettings (timeouts, audio format, provider keys, safety flags)
├── exceptions.py                   # Typed exceptions (TenantIsolationError, ComplianceViolationError, BargeInInterrupt, etc.)
│
├── sessions/                       # Call Session State & Signed Stream Tokens
│   ├── models.py                   # CallSessionState, CallStatus, CallOutcome, CallDirection, TranscriptSegment
│   ├── redis_state.py              # RedisSessionStore with tenant-namespaced keys: voice:{org_id}:session:{call_id}
│   └── session_manager.py          # State machine transitions, mint_stream_token(), verify_stream_token()
│
├── orchestration/                  # Real-Time Audio Loop & Barge-In
│   ├── vad.py                      # EnergyVAD (PCM/mu-law speech activity detection)
│   └── pipeline.py                 # VoiceCallPipeline (STT -> RAG -> Dialogue -> LLM -> TTS + barge-in cancellation)
│
├── conversation/                   # Dialogue State, Prompts & Agent Versioning
│   ├── agent_config.py             # AgentIdentityConfig, AgentLanguageConfig, AgentSalesConfig, PublishedAgentConfig
│   ├── prompts.py                  # build_voice_system_prompt() with prompt-injection & hallucination guardrails
│   └── dialogue_manager.py         # DialogueManager (turn history, EN/HI/Hinglish detection, opt-out & transfer triggers)
│
├── providers/                      # Pluggable Vendor Adapters + Local Sandbox Adapters
│   ├── telephony/
│   │   ├── base.py                 # TelephonyProvider protocol
│   │   ├── twilio_adapter.py       # TwilioTelephonyProvider (REST + HMAC-SHA1 webhook verification)
│   │   └── sandbox.py              # SandboxTelephonyProvider (deterministic local/CI testing, never dials PSTN)
│   ├── stt/
│   │   ├── base.py                 # StreamingSTTProvider protocol
│   │   ├── deepgram.py             # DeepgramSTTProvider (Nova-2 WebSocket streaming)
│   │   └── sandbox.py              # SandboxSTTProvider
│   ├── llm/
│   │   ├── base.py                 # StreamingLLMProvider protocol
│   │   └── streaming_adapter.py    # NexusVoiceLLMAdapter (bridges backend Gemini/OpenAI fallback + sentence chunker)
│   └── tts/
│       ├── base.py                 # StreamingTTSProvider protocol
│       ├── elevenlabs.py           # ElevenLabsTTSProvider (WebSocket streaming)
│       ├── cartesia.py             # CartesiaTTSProvider (Sonic WebSocket streaming)
│       └── sandbox.py              # SandboxTTSProvider
│
├── retrieval/                      # Tenant-Scoped Knowledge Base & RAG
│   ├── ingestion.py                # sanitize_untrusted_text() (prompt-injection defense) & chunk_text()
│   └── rag_engine.py               # KnowledgeRetriever (strictly scoped by organization_id & knowledge_base_id)
│
├── tools/                          # Safe Server-Side Function Calling
│   ├── registry.py                 # VoiceToolRegistry (permission checks, idempotency, server-derived tenant context)
│   └── handlers.py                 # 10 typed handlers (product search, price guard, calendar, opt-out, transfer, etc.)
│
├── compliance/                     # Ethical Calling & Emergency Controls
│   ├── kill_switch.py              # EmergencyKillSwitch (Redis + DB global_outbound_kill_switch)
│   └── policy_engine.py            # CompliancePolicyEngine (consent, DNC, local timezone window, attempt limits)
│
├── post_call/                      # Asynchronous Post-Call Intelligence
│   ├── summarizer.py               # analyze_call_transcript() (summary, outcome, sentiment, objections, action items)
│   └── tasks.py                    # Celery task: voice_engine.post_call.process_completed_call
│
├── observability/                  # Latency Tracking & PII-Safe Logging
│   └── metrics.py                  # CallLatencyMetrics (TTFA, STT, LLM TTFT, TTS TTFB, barge-in count)
│
└── tests/                          # Unit & Cross-Tenant Integration Test Suite
    ├── conftest.py
    ├── unit/
    │   ├── test_phase1_foundations.py
    │   └── test_phase2_to_6_runtime.py
    └── integration/
        └── test_voice_api_and_isolation.py
```

### Connected Repository Files
- **FastAPI Routers:** [voice.py](file:///Users/arpitrajput/Desktop/Nexus-AI-SDR/backend/app/api/v1/voice.py) (`/api/v1/voice/*`), [voice_admin.py](file:///Users/arpitrajput/Desktop/Nexus-AI-SDR/backend/app/api/v1/voice_admin.py) (`/api/v1/admin/voice/*`)
- **Repositories:** [voice_repository.py](file:///Users/arpitrajput/Desktop/Nexus-AI-SDR/backend/app/db/repositories/voice_repository.py)
- **Database Migration:** [033_voice_calling_engine.sql](file:///Users/arpitrajput/Desktop/Nexus-AI-SDR/supabase/migrations/033_voice_calling_engine.sql)
- **Celery Registration:** [celery_app.py](file:///Users/arpitrajput/Desktop/Nexus-AI-SDR/backend/app/core/celery_app.py)
- **Customer UI:** `frontend/app/(dashboard)/voice/**`, `frontend/components/voice/VoiceShell.tsx`, `frontend/lib/api/voice.ts`
- **Super Admin UI:** `apps/admin/src/app/(console)/voice-ops/page.tsx`

---

## 2. System Architecture & Data Flow Diagrams

### 2.1 High-Level Platform Integration
```mermaid
flowchart LR
    UI["Next.js Customer UI (/voice/*)"] -->|JWT Bearer| API["FastAPI (/api/v1/voice/*)"]
    Admin["Nexus Super Admin (/voice-ops)"] -->|Platform Admin JWT| AdminAPI["FastAPI (/api/v1/admin/voice/*)"]
    Tel["Telephony Provider (Twilio / Sandbox)"] -->|Signed Webhook & WS| API

    API --> Engine["voice_engine/ Runtime"]
    AdminAPI --> KillSwitch["EmergencyKillSwitch"]

    Engine --> Redis["Redis (voice:{org_id}:session:{call_id})"]
    Engine --> DB["Supabase Postgres + RLS"]
    Engine --> LLM["Existing Nexus LLM Providers (Gemini / OpenAI)"]
    Engine --> Cal["Existing MeetingService & SuppressionRepo"]

    API -->|Hangup Event| Celery["Celery Worker (post_call.tasks)"]
    Celery --> DB
```

### 2.2 Outbound Call Initiation & Pre-Call Compliance Gate
Every outbound call passes through strict server-side validation before any telephony provider is invoked:

```mermaid
flowchart TD
    Req["POST /api/v1/voice/calls/outbound"] --> Auth["Verify JWT & Resolve organization_id"]
    Auth --> AgentCheck{"Agent has Published\nActive Version?"}
    AgentCheck -- No --> Err400["Reject 400 Bad Request"]
    AgentCheck -- Yes --> KS{"Global Kill Switch\nEngaged?"}
    KS -- Yes --> Err403["Block 403 / 503"]
    KS -- No --> DNC{"Recipient on DNC /\nConsent Revoked?"}
    DNC -- Yes --> Err403
    DNC -- No --> Window{"Within Recipient\nLocal Calling Window?"}
    Window -- No --> Err403
    Window -- Yes --> Mode{"sandbox_mode == true?"}
    Mode -- No --> LiveCheck{"VOICE_OUTBOUND_ENABLED\n& Tenant Enabled?"}
    LiveCheck -- No --> Err403
    LiveCheck -- Yes --> Dial["Initiate Call via TelephonyProvider"]
    Mode -- Yes --> DialSandbox["Initiate Call via SandboxTelephonyProvider"]
    Dial --> Persist["Create CallSession in Redis & Postgres + Mint Stream Token"]
    DialSandbox --> Persist
```

### 2.3 Real-Time Bidirectional Conversation Pipeline
Once the WebSocket stream (`/api/v1/voice/stream/{call_id}`) connects with a valid HMAC-signed token:

```mermaid
sequenceDiagram
    participant Caller as Prospect / Telephony
    participant WS as FastAPI WebSocket
    participant VAD as EnergyVAD & Pipeline
    participant STT as Streaming STT
    participant DM as DialogueManager + RAG
    participant LLM as Streaming LLM
    participant TTS as Streaming TTS

    WS->>DM: opening_greeting() + AI Disclosure
    DM->>TTS: Synthesize greeting
    TTS-->>Caller: Outbound audio frames

    loop Every Audio Turn
        Caller->>WS: Inbound audio frame / utterance
        WS->>VAD: Check speech energy
        alt User speaks during Agent playback
            VAD->>WS: trigger_barge_in() (cancel active TTS)
        end
        WS->>STT: Stream audio
        STT-->>DM: Final transcript + language (en/hi/hinglish)
        alt Opt-Out phrase detected
            DM->>WS: mark_opt_out + polite closing + Complete Call
        else Normal turn
            DM->>DM: Tenant-scoped RAG retrieval (source tracked)
            DM->>LLM: Prompt (untouched system rules + retrieved_context)
            LLM-->>TTS: Sentence-boundary text chunks
            TTS-->>Caller: Stream synthesized audio frames
        end
    end
```

### 2.4 Post-Call Intelligence Flow (Celery)
```mermaid
flowchart LR
    End["Call Completed / Hangup"] --> Enqueue["Dispatch Celery Task:\nvoice_engine.post_call.process_completed_call"]
    Enqueue --> Verify["Re-verify organization_id & call_session_id in Postgres"]
    Verify --> Analyze["analyze_call_transcript()\n(Summary, Outcome, Sentiment, Objections)"]
    Analyze --> UpdateDB["Update voice_call_sessions"]
    UpdateDB --> Meter["Insert voice_usage_records (Minutes, Provider Cost)"]
```

---

## 3. Multi-Tenant Security & Isolation

Every layer enforces strict tenant isolation so **Organization A** can never access **Organization B** data:

1. **Authentication (`backend/app/core/dependencies.py`):** Every customer endpoint requires `CurrentUser` (verified Supabase JWT + active membership). `organization_id` is always resolved from the server-side session/token, never from request body parameters or LLM arguments.
2. **PostgreSQL Row-Level Security (`033_voice_calling_engine.sql`):**
   - Every tenant table has `organization_id UUID NOT NULL REFERENCES public.organizations(id)`.
   - `PUBLIC` and `anon` have zero privileges; `authenticated` has `SELECT` only via `get_user_org_ids()`; all writes go through the backend (`service_role`).
3. **Redis Namespacing (`voice_engine/sessions/redis_state.py`):** Keys follow `voice:{organization_id}:session:{call_session_id}`.
4. **Media WebSocket Security:** `/api/v1/voice/stream/{call_id}` requires an HMAC-SHA256 signed token (`mint_stream_token` / `verify_stream_token`) bound to `(organization_id, call_session_id, expiry)`.
5. **Untrusted Document Defense:** Uploaded knowledge text passes through `sanitize_untrusted_text()` and is wrapped inside `<retrieved_context>` tags in the system prompt.
6. **Price & Tool Guardrails:** `get_allowed_price` validates discounts server-side against `voice_products.max_discount_pct` and `min_allowed_price`.

---

## 4. How to Use the Voice Engine

### A. Via Customer Dashboard UI (`/voice`)
1. Open **Voice SDR** in the sidebar (`/voice`) to view call analytics and recent activity.
2. Go to **Agent Studio** (`/voice/studio`) to configure an agent step-by-step (Identity, Languages: EN/HI/Hinglish, Sales Playbook, Call Behavior, Tools), test a simulated turn, and **Publish** an immutable version.
3. Add approved SKUs and pricing limits in **Products & Pricing** (`/voice/products`) and upload FAQs/docs in **Knowledge Center** (`/voice/knowledge`).
4. Configure calling windows & DNC opt-outs in **Compliance & Numbers** (`/voice/compliance`).
5. Launch a safe simulated call in **Calls & Monitor** (`/voice/calls`) using **Run Sandbox Call**.

### B. Via Python Runtime (`voice_engine` directly)
```python
from uuid import uuid4
from voice_engine.conversation.agent_config import AgentIdentityConfig, PublishedAgentConfig
from voice_engine.conversation.dialogue_manager import DialogueManager
from voice_engine.orchestration.pipeline import VoiceCallPipeline
from voice_engine.providers.llm.streaming_adapter import NexusVoiceLLMAdapter
from voice_engine.providers.stt.sandbox import SandboxSTTProvider
from voice_engine.providers.tts.sandbox import SandboxTTSProvider
from voice_engine.sessions.session_manager import CallSessionManager

org_id = uuid4()
agent = PublishedAgentConfig(
    agent_id=uuid4(),
    agent_version_id=uuid4(),
    organization_id=org_id,
    version_number=1,
    identity=AgentIdentityConfig(agent_name="Aarav", company_identity="Nexus Strategies"),
)
mgr = CallSessionManager()
session = mgr.create_session(
    organization_id=org_id,
    agent_id=agent.agent_id,
    agent_version_id=agent.agent_version_id,
)
pipeline = VoiceCallPipeline(
    session_manager=mgr,
    session=session,
    dialogue=DialogueManager(agent),
    stt=SandboxSTTProvider(),
    llm=NexusVoiceLLMAdapter(),
    tts=SandboxTTSProvider(),
)
```

---

## 5. API Reference

### Customer Voice APIs (`/api/v1/voice`)
| Method & Path | Purpose |
| :--- | :--- |
| `GET /agents`, `POST /agents` | List or create draft voice agents |
| `GET /agents/{agent_id}`, `PATCH /agents/{agent_id}` | Inspect agent + versions, or update draft |
| `POST /agents/{agent_id}/publish` | Freeze & publish immutable version |
| `POST /agents/{agent_id}/rollback/{version_id}` | Rollback active version |
| `POST /agents/{agent_id}/pause`, `/resume`, `/duplicate` | Lifecycle management |
| `POST /agents/{agent_id}/test-turn` | Preview a single conversational turn (EN/HI/Hinglish) |
| `GET /products`, `POST /products`, `DELETE /products/{id}` | Manage approved products & floor prices |
| `GET /knowledge/documents`, `POST /knowledge/documents`, `DELETE /knowledge/documents/{id}` | Upload, chunk, index, or invalidate knowledge docs |
| `GET /phone-numbers`, `POST /phone-numbers` | Manage tenant caller IDs |
| `GET /compliance/settings`, `PATCH /compliance/settings` | Market calling windows & consent policies |
| `POST /compliance/opt-out` | Immediately add a phone number to DNC |
| `GET /campaigns`, `POST /campaigns`, `POST /campaigns/{id}/start`, `/pause` | Voice campaign management |
| `POST /calls/outbound` | Compliance-gated outbound call initiation |
| `GET /calls`, `GET /calls/{call_id}`, `POST /calls/{call_id}/hangup` | Call history, transcripts, and hangup |
| `GET /analytics/overview`, `GET /usage` | Call KPIs and voice metering records |
| `WS /stream/{call_id}?org_id=...&token=...` | Bidirectional audio WebSocket stream |
| `POST /webhooks/{provider}` | Signature-verified inbound telephony webhooks |

### Super Admin Voice APIs (`/api/v1/admin/voice`)
Requires `get_platform_admin` (`platform_admins` table):
- `GET /api/v1/admin/voice/overview` — Platform-wide calls, active sessions, connected minutes, provider costs, and provider health matrix.
- `POST /api/v1/admin/voice/kill-switch` — Engage or release the global outbound emergency kill switch.

---

## 6. Configuration & Environment Variables

Configured in `backend/.env` (see [backend/.env.example](file:///Users/arpitrajput/Desktop/Nexus-AI-SDR/backend/.env.example)):

| Variable | Default | Description |
| :--- | :--- | :--- |
| `VOICE_ENGINE_ENABLED` | `true` | Enables Voice Studio & Sandbox runtime |
| `VOICE_OUTBOUND_ENABLED` | `false` | Safety lock: must be `true` after provider & legal verification for live PSTN dialing |
| `VOICE_STREAM_SIGNING_SECRET` | dev secret | HMAC-SHA256 secret for WebSocket stream tokens |
| `TWILIO_ACCOUNT_SID` / `TWILIO_AUTH_TOKEN` | empty | Optional; Sandbox telephony used when absent |
| `DEEPGRAM_API_KEY` | empty | Optional; Sandbox STT used when absent |
| `ELEVENLABS_API_KEY` / `CARTESIA_API_KEY` | empty | Optional; Sandbox TTS used when absent |

---

## 7. Testing

```bash
# Run all Voice Engine unit & cross-tenant integration tests
PYTHONPATH=.:backend backend/.venv/bin/pytest voice_engine/tests -v

# Run existing Nexus backend unit tests (regression check)
cd backend && .venv/bin/pytest tests/unit -q
```
