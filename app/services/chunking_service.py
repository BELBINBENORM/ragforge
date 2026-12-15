from app.config import settings


def clean_text(text: str) -> str:

    lines = []

    for line in text.splitlines():

        line = " ".join(line.split())

        if line:
            lines.append(line)

    return "\n".join(lines)


def chunk_text(
    text: str,
    chunk_size: int | None = None,
    chunk_overlap: int | None = None,
) -> list[str]:

    text = clean_text(text)

    if not text:
        return []

    chunk_size = (
        chunk_size
        if chunk_size is not None
        else settings.chunk_size
    )

    chunk_overlap = (
        chunk_overlap
        if chunk_overlap is not None
        else settings.chunk_overlap
    )

    if chunk_overlap >= chunk_size:
        raise ValueError(
            "chunk_overlap must be smaller than chunk_size"
        )

    chunks = []

    start = 0
    text_length = len(text)

    while start < text_length:

        end = min(start + chunk_size, text_length)

        if end < text_length:
            # Prefer to break on a newline/space in the back half of the
            # window so chunks do not end mid-word.
            window_start = start + chunk_size // 2
            cut = max(
                text.rfind("\n", window_start, end),
                text.rfind(" ", window_start, end),
            )
            if cut > start:
                end = cut

        chunk = text[start:end].strip()

        if chunk:
            chunks.append(chunk)

        if end >= text_length:
            break

        # Always move forward, even with large overlap.
        start = max(end - chunk_overlap, start + 1)

    return chunks
