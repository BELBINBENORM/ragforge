"""Evaluate a running RAGForge deployment.

Usage:
  python eval/run_eval.py --base https://ragforge-htnl.onrender.com [--ingest] [--judge]

Metrics
  retrieval hit@k   expected document appears among retrieved sources
  MRR               reciprocal rank of the first correct source
  answer match      expected keyword appears in the answer (cheap correctness proxy)
  refusal accuracy  unanswerable questions correctly refused
  faithfulness      (--judge, needs GEMINI_API_KEY) LLM judge: is the answer fully
                    supported by the retrieved context? Hallucination rate = 1 - faithfulness
  latency / tokens  averages from the API response
Writes eval/results.json and eval/results.md.
"""
import argparse
import json
import os
import statistics
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent
NO_ANSWER = "could not find the answer"


def norm(text: str) -> str:
    """Lowercase and collapse all whitespace, incl. non-breaking spaces (U+00A0/U+202F)
    that some models (e.g. gpt-oss) put between a number and its unit."""
    return " ".join(text.split()).lower()


def ingest(client: httpx.Client, base: str) -> None:
    existing = {d["title"] for d in client.get(f"{base}/documents/").json()}
    for path in sorted((ROOT.parent / "data" / "sample_docs").glob("*.txt")):
        if path.stem in existing:
            print(f"skip (exists): {path.stem}")
            continue
        with path.open("rb") as fh:
            doc = client.post(f"{base}/documents/upload", files={"file": (path.name, fh)}).json()
        res = client.post(f"{base}/documents/{doc['id']}/process", timeout=300).json()
        print(f"ingested {path.stem}: {res}")


def ask_with_retry(client: httpx.Client, base: str, question: str, top_k: int, tries: int = 3):
    """POST /chat/ask, retrying 429/502/503/timeouts (free-tier cold starts, Gemini spikes)."""
    last = None
    for i in range(tries):
        try:
            r = client.post(f"{base}/chat/ask", json={"question": question, "top_k": top_k})
            if r.status_code == 200:
                return r
            last = r
            if r.status_code not in (429, 502, 503, 504):
                return r
        except httpx.HTTPError as exc:
            print(f"  retry ({type(exc).__name__}) ...")
        time.sleep(20 * (i + 1))  # back off: retrying fast burns the free-tier quota
    return last


class RateLimited(Exception):
    def __init__(self, wait: float):
        super().__init__(f"rate limited, retry after {wait:.0f}s")
        self.wait = wait


def _judge_llm(prompt: str) -> str:
    """Ask the judge model. Uses Groq if GROQ_API_KEY is set, else Gemini.
    JUDGE_MODEL (env) lets the judge use a different model/quota than the app."""
    if os.environ.get("GROQ_API_KEY"):
        r = httpx.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {os.environ['GROQ_API_KEY']}"},
            json={
                "model": os.environ.get("JUDGE_MODEL") or os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b"),
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0,
            },
            timeout=90,
        )
        if r.status_code == 429:
            try:
                wait = float(r.headers.get("retry-after", 20))
            except ValueError:
                wait = 20
            raise RateLimited(min(wait + 1, 90))
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"]
    from google import genai
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    model = os.environ.get("GEMINI_MODEL", "gemini-3.6-flash")
    return client.models.generate_content(model=model, contents=prompt).text


def judge(question: str, context: str, answer: str) -> bool | None:
    prompt = (
        "You are grading a RAG system. Reply with exactly SUPPORTED or UNSUPPORTED.\n"
        "SUPPORTED = every claim in the ANSWER is backed by the CONTEXT (a refusal "
        "to answer also counts as SUPPORTED).\n\n"
        f"QUESTION: {question}\n\nCONTEXT:\n{context}\n\nANSWER:\n{answer}"
    )
    for i in range(6):
        try:
            text = _judge_llm(prompt).upper()
            return "UNSUPPORTED" not in text and "SUPPORTED" in text
        except RateLimited as rl:
            print(f"  judge rate-limited, waiting {rl.wait:.0f}s", file=sys.stderr)
            time.sleep(rl.wait)
        except Exception as exc:
            if i == 5:
                print("judge failed:", exc, file=sys.stderr)
                return None
            time.sleep(10 * (i + 1))
    print("judge gave up (rate limited)", file=sys.stderr)
    return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8000")
    ap.add_argument("--ingest", action="store_true")
    ap.add_argument("--judge", action="store_true")
    ap.add_argument("--top-k", type=int, default=5)
    ap.add_argument("--judge-delay", type=float, default=8, help="seconds to wait before each judge call")
    ap.add_argument("--delay", type=float, default=15, help="seconds between questions (free Gemini tier is rate limited)")
    args = ap.parse_args()
    base = args.base.rstrip("/")

    cases = json.loads((ROOT / "eval_set.json").read_text())
    rows = []
    with httpx.Client(timeout=180) as client:
        if args.ingest:
            ingest(client, base)
        for c in cases:
            r = ask_with_retry(client, base, c["q"], args.top_k)
            time.sleep(args.delay)  # be gentle with the free tier
            if r is None or r.status_code != 200:
                print("FAILED", c["q"], getattr(r, "status_code", "no response"), (r.text[:200] if r is not None else ""))
                continue
            d = r.json()
            titles = [s["document_title"] for s in d["sources"]]
            unanswerable = c.get("unanswerable", False)
            rank = next((i + 1 for i, t in enumerate(titles) if t == c["doc"]), None)
            refused = NO_ANSWER in norm(d["answer"])
            row = {
                "question": c["q"], "unanswerable": unanswerable, "answer": d["answer"],
                "hit": None if unanswerable else rank is not None,
                "rr": None if unanswerable else (1 / rank if rank else 0.0),
                "match": None if unanswerable else any(norm(k) in norm(d["answer"]) for k in c["keywords"]),
                "refused": refused, "total_ms": d["total_ms"],
                "tokens": (d.get("prompt_tokens") or 0) + (d.get("completion_tokens") or 0),
            }
            if args.judge and d["sources"]:
                time.sleep(args.judge_delay)
                ctx = "\n\n".join(s["content"] for s in d["sources"])
                row["faithful"] = judge(c["q"], ctx, d["answer"])
            rows.append(row)
            print(f"{'OK ' if (row['refused'] if unanswerable else row['match']) else 'BAD'} {c['q']}")

    ans = [r for r in rows if not r["unanswerable"]]
    un = [r for r in rows if r["unanswerable"]]
    faith = [r["faithful"] for r in rows if r.get("faithful") is not None]
    m = {
        "questions": len(rows),
        "retrieval_hit_at_k": sum(r["hit"] for r in ans) / len(ans) if ans else None,
        "mrr": statistics.mean(r["rr"] for r in ans) if ans else None,
        "answer_match": sum(r["match"] for r in ans) / len(ans) if ans else None,
        "refusal_accuracy": sum(r["refused"] for r in un) / len(un) if un else None,
        "faithfulness": sum(faith) / len(faith) if faith else None,
        "answers_judged": len(faith),
        "avg_latency_ms": statistics.mean(r["total_ms"] for r in rows) if rows else None,
        "avg_tokens": statistics.mean(r["tokens"] for r in rows) if rows else None,
    }
    (ROOT / "results.json").write_text(json.dumps({"metrics": m, "rows": rows}, indent=2))
    fmt = lambda v: "n/a" if v is None else (f"{v:.2f}" if isinstance(v, float) else str(v))
    md = ["# Evaluation results", "", "| Metric | Value |", "|---|---|"] + [f"| {k} | {fmt(v)} |" for k, v in m.items()]
    (ROOT / "results.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
