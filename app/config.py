from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):

    database_url: str

    # "groq" (default) or "gemini"
    llm_provider: str = "groq"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.6-flash"
    # Optional second model tried if the primary is overloaded (e.g. "gemini-2.5-flash").
    gemini_fallback_model: str = ""
    llm_max_retries: int = 3

    # Groq (OpenAI-compatible API). Used when LLM_PROVIDER=groq.
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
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