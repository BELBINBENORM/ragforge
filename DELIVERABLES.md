# Deliverables checklist (mapped to the project brief)

| # | Brief deliverable | Where it is | Status |
|---|---|---|---|
| 1 | Source code (ingestion, RAG backend, chat UI) | `app/`, `tests/`, `eval/` | Done |
| 2 | Vector DB populated with a knowledge base | Neon + pgvector; sample docs in `data/sample_docs/` | Done (re-ingest after chunk-size change, see below) |
| 3 | Deployed, accessible chatbot | https://ragforge-htnl.onrender.com/chat-ui | Done |
| 4 | Monitoring dashboard | `/dashboard` | Done; add screenshots to `docs/screenshots/` |
| 5 | Project report | `REPORT.md` | Done; update section 5 if you get a full 19/19 run |

## Render environment (Groq)
Required: `DATABASE_URL`, `LLM_PROVIDER=groq`, `GROQ_API_KEY`, `GROQ_MODEL=openai/gpt-oss-120b`. See `.env.example`. Check `/health/llm`.
For the eval judge, set `$env:GROQ_API_KEY` in PowerShell too. Never commit keys.

## Optional: get a full 19/19 evaluation
1. Chunking now defaults to 400/80; no env change needed (optionally set `GROQ_FALLBACK_MODEL`).
2. In `/chat-ui`, delete both Acme documents (chunks are only built at ingest).
3. `python eval/run_eval.py --base https://ragforge-htnl.onrender.com --ingest --judge --delay 25`
4. Paste the table from `eval/results.md` into `REPORT.md` section 5 and drop the "12 of 19" caveat.
Check `/metrics/recent` if questions fail: the `error` field shows whether it is a 429 or a 503.

## Before submitting
- Ask ~10 questions in `/chat-ui`, rate some 👍/👎, open `/dashboard`, and save screenshots of both.
- Submit: repo link, live URL, `REPORT.md`, screenshots.
