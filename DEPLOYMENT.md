# Deployment

## Architecture

The application uses a managed Neon PostgreSQL database with the
pgvector extension and the Groq API (OpenAI-compatible, `openai/gpt-oss-120b`).

```text
                         Internet
                            |
                            v
                    FastAPI Application
                            |
              +-------------+-------------+
              |                           |
              v                           v
        Groq API                    Neon PostgreSQL
                                      |
                                      v
                                   pgvector
```

## Environment

Required: `DATABASE_URL`, `GROQ_API_KEY`. Optional: `GROQ_MODEL` (default `openai/gpt-oss-120b`),
`GROQ_BASE_URL`, `GROQ_FALLBACK_MODEL`, `GROQ_REASONING_EFFORT`. Check `/health/llm` after deploying.

## Render notes (v2)

- Start command is in the Dockerfile; set env vars from `.env.example` in the Render dashboard.
- Tables (`query_logs`) and the HNSW index are created automatically on startup.
- The free tier has an ephemeral disk: uploaded originals are lost on redeploy, but chunks and
  embeddings stay in Neon. Re-run `python eval/run_eval.py --ingest` to restore sample docs.
- Memory: embeddings run on `fastembed` (ONNX, no torch), which fits a 512 MB instance.
