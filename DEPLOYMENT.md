# Deployment

## Architecture

The application uses a managed Neon PostgreSQL database with the
pgvector extension and Google's Gemini API.

```text
                         Internet
                            |
                            v
                    FastAPI Application
                            |
              +-------------+-------------+
              |                           |
              v                           v
        Gemini API                  Neon PostgreSQL
                                      |
                                      v
                                   pgvector

## Render notes (v2)

- Start command is in the Dockerfile; set env vars from `.env.example` in the Render dashboard.
- Tables (`query_logs`) and the HNSW index are created automatically on startup.
- The free tier has an ephemeral disk: uploaded originals are lost on redeploy, but chunks and
  embeddings stay in Neon. Re-run `python eval/run_eval.py --ingest` to restore sample docs.
- Memory: sentence-transformers needs roughly 500 MB; use at least a 512 MB instance.
