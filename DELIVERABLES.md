# Deliverables checklist (mapped to the project brief)

| # | Brief deliverable | Where it is | Status |
|---|---|---|---|
| 1 | Source code (ingestion, RAG backend, chat UI) | `app/` (services, routers, static UI), `tests/`, `eval/` | Done |
| 2 | Vector DB populated with the knowledge base | Neon Postgres + pgvector, HNSW index. Sample KB in `data/sample_docs/` | **You: run the ingest step below once on the live site** |
| 3 | Deployed, accessible chatbot | Render: `/chat-ui` (chat), `/docs` (API) | Done once the new commit is redeployed |
| 4 | Monitoring dashboard (live/historical) | `/dashboard` | **You: generate ~20 queries, then screenshot** |
| 5 | Project report (architecture, evaluation, learnings) | `REPORT.md` | **You: paste eval numbers + screenshots** |

## Steps to finish (about 10 minutes)
1. `git add -A && git commit -m "Polish UI, add sample KB, report" && git push` (Render redeploys).
2. Wake the service: open `https://ragforge-htnl.onrender.com/health/`.
3. Ingest and evaluate:
   `python eval/run_eval.py --base https://ragforge-htnl.onrender.com --ingest --judge`
   (`--judge` needs `GEMINI_API_KEY` in your shell). Paste `eval/results.md` into REPORT.md section 5.
4. Open `/chat-ui`, ask a few questions, click 👍/👎, then open `/dashboard` and screenshot it for REPORT.md section 6.
5. Submit: repo link, live URL (`/chat-ui`), `REPORT.md`, dashboard screenshots.
