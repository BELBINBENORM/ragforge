from app.services.chunking_service import chunk_text


def test_chunk_text():

    text = "A" * 2500

    chunks = chunk_text(
        text,
        chunk_size=1000,
        chunk_overlap=200,
    )

    assert len(chunks) > 1

    assert all(
        len(chunk) <= 1000
        for chunk in chunks
    )


def test_empty_text():

    assert chunk_text("") == []


def test_whitespace_text():

    assert chunk_text("   ") == []

def test_chunks_break_on_word_boundaries():
    text = " ".join(f"word{i}" for i in range(400))
    chunks = chunk_text(text, chunk_size=200, chunk_overlap=40)
    assert len(chunks) > 1
    assert all(len(c) <= 200 for c in chunks)
    # no chunk should end in a partial token
    valid = {f"word{i}" for i in range(400)}
    assert all(c.split()[-1] in valid for c in chunks)


def test_overlap_makes_progress():
    chunks = chunk_text("x " * 500, chunk_size=100, chunk_overlap=99)
    assert len(chunks) > 1
