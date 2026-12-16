from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):

    database_url: str

    # LLM: Groq's OpenAI-compatible Chat Completions API (default model: OpenAI gpt-oss-120b).
    llm_max_retries: int = 3

    groq_api_key: str = ""
    groq_base_url: str = "https://api.groq.com/openai/v1"
    groq_model: str = "openai/gpt-oss-120b"
    # Optional second model tried if the primary is rate limited / overloaded (e.g. "openai/gpt-oss-20b").
    groq_fallback_model: str = ""
    groq_reasoning_effort: str = ""  # "low" | "medium" | "high" for gpt-oss models; empty = default

    embedding_model: str = "all-MiniLM-L6-v2"

    upload_dir: str = "data/documents"

    chunk_size: int = 400
    chunk_overlap: int = 80

    top_k: int = 5
    similarity_threshold: float = 0.35

    max_file_size_mb: int = 20

    max_chat_history: int = 10

    # Cost estimation (USD per 1M tokens). Approximate Groq gpt-oss-120b pricing; adjust as needed.
    price_input_per_1m: float = 0.15
    price_output_per_1m: float = 0.75

    # Answers with a best-match similarity below this are flagged as weak retrieval.
    low_similarity_flag: float = 0.45

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
    )


settings = Settings()