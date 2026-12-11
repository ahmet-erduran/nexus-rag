"""Document lifecycle through the API."""

import asyncio
import uuid
from collections.abc import AsyncIterator

import pytest
from sqlalchemy import func, select

from nexus_rag.db.models import Chunk, Document
from nexus_rag.retrieval.store import VectorStore
from tests.conftest import ApiUser
from tests.files import make_docx, make_pdf


async def points(user: ApiUser, kb: str) -> int:
    name = VectorStore.collection(uuid.UUID(kb))
    return (await user.container.qdrant.count(name)).count


async def test_all_formats_are_searchable_with_locations(alice: ApiUser) -> None:
    kb = await alice.create_kb()
    files: list[tuple[str, str | bytes]] = [
        ("manual.pdf", make_pdf(["Cover page", "The turbine spins at 3000 rpm."])),
        ("travel.docx", make_docx()),
        ("notes.txt", "The password policy demands sixteen characters."),
        ("guide.md", "# Guide\n\n## Cleaning\n\nUse isopropyl alcohol on lenses."),
        ("codes.csv", "code,meaning\nE1,Low battery\nE2,Sensor drift detected\n"),
        ("page.html", "<h1>Visitors</h1><p>Guests register at reception.</p>"),
    ]
    for name, content in files:
        document = await alice.upload(kb, name, content)
        assert document["status"] == "ready", document["error"]
        assert document["chunk_count"] > 0
    expectations = {
        "turbine rpm": ("manual.pdf", "p. 2", None),
        "economy class flights": ("travel.docx", "", "Travel Handbook > Flights"),
        "password characters": ("notes.txt", "", None),
        "isopropyl alcohol": ("guide.md", "", "Guide > Cleaning"),
        "sensor drift": ("codes.csv", "row 2-3", None),
        "guests reception": ("page.html", "", "Visitors"),
    }
    for query, (filename, location, section) in expectations.items():
        hit = (await alice.search(kb, query))[0]
        assert (hit["filename"], hit["section"]) == (filename, section)
        if filename == "manual.pdf":
            assert hit["location"].startswith("p. 1")  # both short pages fit in one passage
        else:
            assert hit["location"] == location


async def test_identical_upload_is_deduplicated(alice: ApiUser) -> None:
    kb, other = await alice.create_kb(), await alice.create_kb()
    first = await alice.upload(kb, "a.txt", "Same content.")
    response = await alice.client.post(
        f"/api/v1/knowledge-bases/{kb}/documents", files={"file": ("b.txt", b"Same content.")}
    )
    assert response.json()["duplicate"] is True
    assert response.json()["document"]["id"] == first["id"]
    # Deduplication is per knowledge base.
    assert (await alice.upload(other, "a.txt", "Same content."))["id"] != first["id"]


async def test_concurrent_identical_uploads_create_one_document(alice: ApiUser) -> None:
    kb = await alice.create_kb()
    responses = await asyncio.gather(
        *(
            alice.client.post(
                f"/api/v1/knowledge-bases/{kb}/documents", files={"file": ("a.txt", b"Race.")}
            )
            for _ in range(4)
        )
    )
    await alice.settle()
    assert {r.status_code for r in responses} == {202}
    assert len({r.json()["document"]["id"] for r in responses}) == 1
    assert sum(not r.json()["duplicate"] for r in responses) == 1


async def test_update_replaces_content_and_vectors(alice: ApiUser) -> None:
    kb = await alice.create_kb()
    document = await alice.upload(kb, "limits.txt", "The spending limit is 100 EUR.")
    [old_hit] = await alice.search(kb, "spending limit")
    response = await alice.client.put(
        f"/api/v1/documents/{document['id']}/content",
        files={"file": ("limits.txt", b"The spending limit is 250 EUR.")},
    )
    assert (response.status_code, response.json()["version"]) == (202, 2)
    await alice.settle()
    [hit] = await alice.search(kb, "spending limit")
    assert "250" in hit["text"]
    assert await points(alice, kb) == 1
    assert (await alice.client.get(f"/api/v1/chunks/{old_hit['chunk_id']}")).status_code == 404


async def test_failed_update_keeps_the_old_version_searchable(alice: ApiUser) -> None:
    kb = await alice.create_kb()
    document = await alice.upload(kb, "limits.txt", "The spending limit is 100 EUR.")
    url = f"/api/v1/documents/{document['id']}"
    await alice.client.put(f"{url}/content", files={"file": ("bad.pdf", b"%PDF-1.4 broken")})
    await alice.settle()
    updated = (await alice.client.get(url)).json()
    assert updated["status"] == "failed"
    assert "PDF" in updated["error"]
    assert (updated["version"], updated["indexed_version"]) == (2, 1)
    assert "100 EUR" in (await alice.search(kb, "spending limit"))[0]["text"]


async def test_superseded_job_does_not_overwrite_newer_content(alice: ApiUser) -> None:
    kb = await alice.create_kb()
    document = await alice.upload(kb, "a.txt", "Version one.")
    url = f"/api/v1/documents/{document['id']}/content"
    for text in (b"Version two.", b"Version three."):
        await alice.client.put(url, files={"file": ("a.txt", text)})
    await alice.settle()
    await alice.container.ingestion.ingest(uuid.UUID(document["id"]), 2)
    assert [h["text"] for h in await alice.search(kb, "version")] == ["Version three."]
    assert await points(alice, kb) == 1


async def test_ingestion_is_idempotent(alice: ApiUser) -> None:
    kb = await alice.create_kb()
    document = await alice.upload(kb, "a.txt", "Delivered twice.")
    await alice.container.ingestion.ingest(uuid.UUID(document["id"]), 1)
    assert await points(alice, kb) == 1


async def test_passages_of_another_version_are_never_returned(alice: ApiUser) -> None:
    kb = await alice.create_kb()
    document = await alice.upload(kb, "a.txt", "The quokka smiles.")
    assert len(await alice.search(kb, "quokka")) == 1
    async with alice.container.sessions.begin() as session:
        stored = await session.get_one(Document, uuid.UUID(document["id"]))
        stored.indexed_version = 2
    assert await alice.search(kb, "quokka") == []


async def test_delete_removes_rows_vectors_and_file(alice: ApiUser) -> None:
    kb = await alice.create_kb()
    document = await alice.upload(kb, "a.txt", "Delete me.")
    assert (await alice.client.delete(f"/api/v1/documents/{document['id']}")).status_code == 204
    assert await alice.search(kb, "delete") == []
    await alice.settle()
    assert await points(alice, kb) == 0
    async with alice.container.sessions() as session:
        assert await session.scalar(select(func.count(Chunk.id))) == 0
    files = alice.container.settings.data_dir / "files"
    assert not [p for p in files.rglob("*") if p.is_file()]


async def test_delete_knowledge_base(alice: ApiUser) -> None:
    kb = await alice.create_kb()
    await alice.upload(kb, "a.txt", "Text.")
    assert (await alice.client.delete(f"/api/v1/knowledge-bases/{kb}")).status_code == 204
    await alice.settle()
    name = VectorStore.collection(uuid.UUID(kb))
    assert not await alice.container.qdrant.collection_exists(name)


async def test_reindex_applies_new_chunking(alice: ApiUser) -> None:
    kb = await alice.create_kb(chunking={"chunk_size": 400, "chunk_overlap": 0})
    text = " ".join(f"Sentence {i} describes the pump." for i in range(60))
    before = await alice.upload(kb, "a.txt", text)
    url = f"/api/v1/knowledge-bases/{kb}"
    changes = {"chunking": {"strategy": "sentence", "chunk_size": 64, "chunk_overlap": 0}}
    assert (await alice.client.patch(url, json=changes)).status_code == 200
    assert (await alice.client.post(f"{url}/reindex")).json() == {"documents": 1}
    await alice.settle()
    after = (await alice.client.get(f"/api/v1/documents/{before['id']}")).json()
    assert after["chunk_count"] > before["chunk_count"]
    assert await points(alice, kb) == after["chunk_count"]


async def test_changed_embedding_model_needs_reindex(
    alice: ApiUser, monkeypatch: pytest.MonkeyPatch
) -> None:
    kb = await alice.create_kb()
    document = await alice.upload(kb, "a.txt", "Some pump text.")
    container = alice.container
    monkeypatch.setattr(type(container.embedder), "model_name", "other-model")
    monkeypatch.setattr(container.search, "_model_name", "other-model")
    url = f"/api/v1/knowledge-bases/{kb}"
    response = await alice.client.post(f"{url}/retrieve", json={"query": "pump"})
    assert response.status_code == 409
    assert (await alice.client.post(f"{url}/reindex")).status_code == 202
    await alice.settle()
    assert (await alice.search(kb, "pump"))[0]["document_id"] == document["id"]


@pytest.mark.parametrize(
    ("name", "data", "status"),
    [
        ("run.exe", b"MZ", 415),
        ("fake.pdf", b"plain text", 415),
        ("empty.txt", b"", 415),
        ("big.txt", b"a" * (1024 * 1024 + 1), 413),
        ("huge.txt", b"a" * (1024 * 1024 * 2), 413),
    ],
)
async def test_rejected_uploads(alice: ApiUser, name: str, data: bytes, status: int) -> None:
    kb = await alice.create_kb()
    response = await alice.client.post(
        f"/api/v1/knowledge-bases/{kb}/documents", files={"file": (name, data)}
    )
    assert response.status_code == status
    assert response.json()["error"]["message"]
    documents = (await alice.client.get(f"/api/v1/knowledge-bases/{kb}/documents")).json()
    assert documents["total"] == 0


async def test_chunked_body_without_length_is_limited(alice: ApiUser) -> None:
    kb = await alice.create_kb()

    async def endless() -> AsyncIterator[bytes]:
        yield b'--x\r\nContent-Disposition: form-data; name="file"; filename="a.txt"\r\n\r\n'
        for _ in range(100):
            yield b"a" * 65536

    response = await alice.client.post(
        f"/api/v1/knowledge-bases/{kb}/documents",
        content=endless(),
        headers={"content-type": "multipart/form-data; boundary=x"},
    )
    assert response.status_code == 413


async def test_download_is_never_rendered_inline(alice: ApiUser) -> None:
    kb = await alice.create_kb()
    source = b"<h1>Hi</h1><script>alert(1)</script>"
    document = await alice.upload(kb, 'a"b;é.html', source)
    response = await alice.client.get(f"/api/v1/documents/{document['id']}/download")
    assert response.content == source
    assert response.headers["content-type"] == "application/octet-stream"
    assert response.headers["content-disposition"].startswith("attachment;")
    assert response.headers["x-content-type-options"] == "nosniff"


async def test_source_preview_returns_neighbours(alice: ApiUser) -> None:
    kb = await alice.create_kb(chunking={"chunk_size": 32, "chunk_overlap": 0})
    document = await alice.upload(
        kb, "a.md", "# A\n\nFirst part.\n\n# B\n\nSecond part.\n\n# C\n\nThird part."
    )
    chunks = (await alice.client.get(f"/api/v1/documents/{document['id']}/chunks")).json()
    assert chunks["total"] == 3
    preview = (await alice.client.get(f"/api/v1/chunks/{chunks['items'][1]['id']}")).json()
    assert [preview[key]["text"] for key in ("before", "chunk", "after")] == [
        "First part.", "Second part.", "Third part.",
    ]  # fmt: skip


async def test_queue_outage_is_reported_on_the_document(
    alice: ApiUser, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def broken(*_: object) -> None:
        raise ConnectionError("redis is down")

    kb = await alice.create_kb()
    monkeypatch.setattr(alice.container.jobs, "ingest", broken)
    document = await alice.upload(kb, "a.txt", "Text.")
    assert document["status"] == "failed"
    assert "queue" in document["error"]
