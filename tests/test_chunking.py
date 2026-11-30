from app.chunking import chunk_markdown

DOC = """# Services

## Energy procurement
We compare suppliers.

## Prices
Not published.

<!-- TODO: confirm opening hours -->
"""


def test_one_chunk_per_section_and_heading_only_sections_dropped():
    chunks = chunk_markdown(DOC, "02-services.md")
    assert [c["title"] for c in chunks] == ["Energy procurement", "Prices"]


def test_todo_comments_are_removed():
    chunks = chunk_markdown(DOC, "02-services.md")
    assert all("TODO" not in c["content"] for c in chunks)


def test_ids_are_valid_search_keys():
    chunks = chunk_markdown(DOC, "02 services.md")
    assert chunks[0]["id"] == "02-services-md-0"
