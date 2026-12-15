# RAGForge: End-to-End LLM Chatbot with RAG, Monitoring & Deployment

## 1. Problem and goals
Plain LLMs hallucinate and cannot see private documents, and give no visibility once deployed.
RAGForge answers from a custom knowledge base, logs every interaction and runs as a live web app.

## 2. Architecture
```
Chat UI (/chat-ui) ──► POST /chat/ask
   1. embed query (all-MiniLM-L6-v2, 384-d)
   2. top-k cosine search (Neon PostgreSQL + pgvector, HNSW index)
   3. prompt = system rules + history + retrieved context
   4. Gemini generates a grounded answer (refuses when unsupported)
   ──► query_logs (latency split, tokens, cost, similarity, feedback)
   ──► /metrics/* ──► Monitoring dashboard (/dashboard)
Deployment: Docker image on Render; Neon for storage; Gemini API.
```
Advanced mode: `/agent/run` lets Gemini call MCP tools (`search_documents`, `get_conversation_history`).

## 3. Implementation
- **Chat UI** (`/chat-ui`): upload/delete documents, chat history, grounded answers with expandable sources, latency/token/cost per answer, 👍/👎 with optional comment.
- **Ingestion:** PDF / DOCX / TXT extraction, whitespace-aware chunking (1000 chars, 200 overlap), batch embeddings.
- **Retrieval:** pgvector cosine distance, similarity threshold 0.35, top-k 5.
- **Generation:** Gemini, strict grounding prompt, exact refusal sentence.
- **Monitoring:** per-request log; dashboard with usage, latency (p50/p95, retrieval vs generation), tokens and cost, feedback, flagged answers, peak hours.

## 4. Knowledge base
`data/sample_docs/`: Acme Support FAQ and Remote Work Policy (synthetic company documents written for this demo; replace or extend with your own domain). The evaluation set in `eval/eval_set.json` is written against these two files.

## 5. Evaluation results
_Run `python eval/run_eval.py --base https://ragforge-htnl.onrender.com --ingest --judge` and paste `eval/results.md` here (19 questions: 16 answerable, 3 unanswerable)._

| Metric | Value |
|---|---|
| Retrieval hit@5 | |
| MRR | |
| Answer match | |
| Refusal accuracy (unanswerable) | |
| Faithfulness (LLM judge) / hallucination rate | |
| Avg latency / tokens | |
| Thumbs-up ratio (live feedback) | |

## 6. Monitoring screenshots
_Add screenshots of `/dashboard` after generating some traffic._

## 7. Key learnings and limitations
- Retrieval threshold trades recall for fewer hallucinations.
- Free-tier cold starts dominate worst-case latency.
- Uploaded files live on ephemeral disk; chunks and embeddings persist in Neon.
- No auth (out of scope); CORS is open for the demo.
- Future work: re-ranking, hybrid search, streaming responses, S3 storage.
