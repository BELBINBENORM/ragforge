# RAGForge: End-to-End LLM Chatbot with RAG, Monitoring & Deployment

**Live app:** https://ragforge-htnl.onrender.com/chat-ui  |  **Dashboard:** `/dashboard`  |  **API docs:** `/docs`
**Repository:** https://github.com/BELBINBENORM/ragforge

## 1. Problem and goals
Plain LLMs hallucinate, cannot see private documents, and give no visibility once deployed. RAGForge is a
chatbot that (1) retrieves relevant context from a custom document set before answering, (2) logs and monitors
every interaction, and (3) runs as a deployed web application.

| Objective in the brief | How it is met |
|---|---|
| Ingestion pipeline: chunk + embed a knowledge base | PDF/DOCX/TXT extraction, overlap chunking, batch embeddings (`/documents/upload`, `/documents/{id}/process`) |
| Vector store for semantic search | PostgreSQL + pgvector on Neon, cosine distance, HNSW index |
| LLM + retrieved context (RAG) | Groq `openai/gpt-oss-120b` by default (switchable with `LLM_PROVIDER`, Gemini also supported), strict grounding prompt; refuses when context does not support an answer |
| Simple chat interface | `/chat-ui`: upload/delete documents, chat history, sources, 👍/👎 |
| Monitoring: latency, tokens, retrieval quality, feedback | `query_logs` table, `/metrics/*` API, `/dashboard` |
| Live deployment | Docker image on Render (free tier), Neon database |

## 2. Architecture
```
Chat UI (/chat-ui) ──► POST /chat/ask
   1. embed query            (all-MiniLM-L6-v2, 384-d, fastembed/ONNX)
   2. top-k cosine search    (Neon PostgreSQL + pgvector, HNSW index)
   3. prompt = rules + chat history + retrieved context
   4. LLM generates answer   (Gemini or Groq; retry / fallback model; refuses when unsupported)
   ──► query_logs  (retrieval ms, generation ms, tokens, cost, similarity, feedback)
   ──► /metrics/*  ──► Monitoring dashboard (/dashboard)
Deployment: Dockerfile -> Render web service; Neon (storage); Gemini or Groq API.
```
An advanced `/agent/run` endpoint lets Gemini call MCP tools (`search_documents`, `get_conversation_history`).

## 3. Implementation
- **Ingestion:** text extraction (PyMuPDF, python-docx), whitespace-aware chunking (defaults `CHUNK_SIZE=400` / `CHUNK_OVERLAP=80`), batch embedding.
- **Retrieval:** pgvector cosine search, similarity threshold 0.35, top-k 5. If nothing passes the threshold the app refuses without calling the LLM (saves tokens, prevents hallucination).
- **Generation:** Gemini or Groq (OpenAI-compatible API, `gpt-oss-120b`), chosen by `LLM_PROVIDER`; system prompt requires answers only from context and an exact refusal sentence otherwise. Transient errors: short backoff for 503s; on 429 (quota) it switches to an optional fallback model or waits once instead of hammering the API.
- **Logging and monitoring:** every `/chat/ask` and `/agent/run` call is stored with the latency split (retrieval vs generation), tokens, estimated cost, top/avg similarity, feedback and error. An answer is **flagged** if it is a refusal, errored, got 👎, or its best similarity is below 0.45.
- **Dashboard:** queries per day, active sessions, peak hours, avg/p50/p95 latency, retrieval vs generation time, tokens and estimated cost, thumbs up/down, follow-up rate, flagged-answer table.
- **Tests:** 25 of 27 automated tests pass without infrastructure (the other 2 need a live Postgres).

## 4. Knowledge base
`data/sample_docs/`: *Acme Support FAQ* and *Remote Work and Leave Policy*, synthetic company documents written
for this demo. The 19-question evaluation set (`eval/eval_set.json`, 16 answerable + 3 unanswerable) is written against them.

## 5. Evaluation
Run with `python eval/run_eval.py --base https://ragforge-htnl.onrender.com --judge`.
Metrics: retrieval hit@5, MRR, answer match (expected keyword in the answer), refusal accuracy on unanswerable
questions, faithfulness (LLM judge: every claim supported by the retrieved context; hallucination rate = 1 − faithfulness),
latency and tokens.

**Best completed run: 12 of 19 questions** (10 answerable, 2 unanswerable). The other 7 returned errors from the
Gemini API (free tier: HTTP 429 rate limit and 503 "high demand"; see Google AI Studio usage in section 7), so they are
not scored. These figures are therefore indicative, not a full-set result.

| Metric | Value (12 questions scored) |
|---|---|
| Retrieval hit@5 | 0.80 |
| MRR | 0.75 |
| Answer match | 0.80 |
| Refusal accuracy (unanswerable) | 1.00 (2/2) |
| Faithfulness (LLM judge) | 1.00, i.e. 0% hallucination rate |
| Avg latency / tokens per answer | 16.2 s (includes API retries) / 382 |

**Findings**
- Retrieval and grounding work: no answer contained unsupported claims, and unanswerable questions (world cup winner, CEO address) were refused.
- The two misses ("home office stipend", "lost device report time") were refusals caused by retrieval: the policy text was stored as only 2 large chunks mixing many topics, which dilutes the embedding below the 0.35 threshold. Fix: smaller chunks (`CHUNK_SIZE=400`, `CHUNK_OVERLAP=80`) and re-ingesting.
- Latency is dominated by the LLM call and retries, not retrieval (see dashboard: retrieval is tens of ms).

## 6. Monitoring dashboard
`/dashboard` shows the live and historical metrics listed in section 3. Screenshots: see `docs/screenshots/` (add after generating traffic).

## 7. Deployment notes and challenges
- **Memory:** the first deployment used sentence-transformers + torch and exceeded the free tier's 512 MB limit (Render "exceeded its memory limit" restarts, 502 errors). Switching to `fastembed` (same model, ONNX runtime, same 384-d vectors) removed torch and fixed the crashes without re-embedding.
- **LLM availability:** on the Gemini free tier, Google AI Studio's usage page shows 429 (rate limit) and 503 (capacity) errors on `gemini-3.6-flash`. Mitigations: quota-aware retry logic, optional `GEMINI_FALLBACK_MODEL`, paced evaluation (`--delay`).
- **Chunking:** the first chunk size was too large for short documents (section 5).
- **Cold starts:** the free instance sleeps; the first request can take about a minute (the UI shows a notice).

## 8. Key learnings and limitations
- A similarity threshold trades recall for fewer hallucinations; chunk size directly affects it.
- Observability (per-request logs, flagged answers) made the failures above diagnosable.
- Uploaded originals live on ephemeral disk; chunks and embeddings persist in Neon.
- No authentication and open CORS (out of scope for the brief); free-tier hosting and API limits.
- **Future work:** re-ranking, hybrid (keyword + vector) search, streaming responses, a paid or self-hosted LLM tier, object storage for originals, automated alerts on the dashboard.
