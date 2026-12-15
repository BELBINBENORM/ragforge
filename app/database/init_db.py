from sqlalchemy import text

from app.database.connection import engine
from app.database.models import Base


def initialize_database():

    with engine.begin() as connection:

        connection.execute(
            text("CREATE EXTENSION IF NOT EXISTS vector")
        )

    Base.metadata.create_all(
        bind=engine
    )

    # Approximate-nearest-neighbour index for fast cosine search.
    with engine.begin() as connection:
        connection.execute(
            text(
                "CREATE INDEX IF NOT EXISTS chunks_embedding_hnsw "
                "ON chunks USING hnsw (embedding vector_cosine_ops)"
            )
        )


if __name__ == "__main__":
    initialize_database()

    print(
        "Database tables and pgvector extension initialized."
    )