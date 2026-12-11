"""One user must never reach another user's private documents, through any endpoint.

Each probe uses ids that really exist, so a pass means access was denied, not that the
request was malformed.
"""

import uuid
from typing import Any

import httpx
import pytest
from qdrant_client.http.exceptions import ResponseHandlingException
from sqlalchemy import event, func, select, update

from nexus_rag.api.routers import documents
from nexus_rag.db.models import Chunk, Document
from nexus_rag.retrieval.bm25 import encode_query
from nexus_rag.retrieval.store import AccessScope, VectorStore
from tests.conftest import ApiUser

SECRET = "The merger codename is BLUEHERON and closes in October."


async def test_every_endpoint_denies_a_stranger(alice: ApiUser, bob: ApiUser) -> None:
    kb = await alice.create_kb()
    document = await alice.upload(kb, "merger.txt", SECRET)
    [hit] = await alice.search(kb, "merger codename")
    chat = await alice.client.post(
        f"/api/v1/knowledge-bases/{kb}/chat", json={"question": "What is the merger codename?"}
    )
    assert "BLUEHERON" in chat.text
    [conversation] = (await alice.client.get(f"/api/v1/knowledge-bases/{kb}/conversations")).json()
    doc, talk = document["id"], conversation["id"]
    file = {"file": ("x.txt", b"overwrite")}
    probes: list[tuple[str, str, dict[str, Any]]] = [
        ("GET", f"/knowledge-bases/{kb}", {}),
        ("PATCH", f"/knowledge-bases/{kb}", {"json": {"name": "x"}}),
        ("DELETE", f"/knowledge-bases/{kb}", {}),
        ("POST", f"/knowledge-bases/{kb}/reindex", {}),
        ("GET", f"/knowledge-bases/{kb}/members", {}),
        ("PUT", f"/knowledge-bases/{kb}/members", {"json": {"email": bob.email, "role": "viewer"}}),
        ("DELETE", f"/knowledge-bases/{kb}/members/{bob.id}", {}),
        ("GET", f"/knowledge-bases/{kb}/documents", {}),
        ("POST", f"/knowledge-bases/{kb}/documents", {"files": file}),
        ("POST", f"/knowledge-bases/{kb}/retrieve", {"json": {"query": "merger codename"}}),
        ("POST", f"/knowledge-bases/{kb}/chat", {"json": {"question": "merger codename?"}}),
        ("GET", f"/knowledge-bases/{kb}/conversations", {}),
        ("GET", f"/documents/{doc}", {}),
        ("PATCH", f"/documents/{doc}", {"json": {"restricted": False}}),
        ("DELETE", f"/documents/{doc}", {}),
        ("PUT", f"/documents/{doc}/content", {"files": file}),
        ("POST", f"/documents/{doc}/reprocess", {}),
        ("GET", f"/documents/{doc}/download", {}),
        ("GET", f"/documents/{doc}/chunks", {}),
        ("GET", f"/chunks/{hit['chunk_id']}", {}),
        ("GET", f"/conversations/{talk}", {}),
        ("DELETE", f"/conversations/{talk}", {}),
    ]
    for method, path, options in probes:
        response = await bob.client.request(method, f"/api/v1{path}", **options)
        assert response.status_code == 404, f"{method} {path}: {response.status_code}"
        assert "BLUEHERON" not in response.text
        assert "merger" not in response.text
    assert (await bob.client.get("/api/v1/knowledge-bases")).json() == []
    # Nothing was changed by the attempts.
    assert (await alice.search(kb, "merger codename"))[0]["text"] == SECRET


async def test_every_endpoint_requires_authentication(app: Any, anonymous: Any) -> None:
    public = {
        "/api/v1/auth/register", "/api/v1/auth/login", "/api/v1/auth/refresh",
        "/api/v1/auth/logout", "/api/v1/system", "/health/live", "/health/ready",
    }  # fmt: skip
    checked = 0
    for path, methods in app.openapi()["paths"].items():
        if path in public:
            continue
        url = path
        for name in ("kb_id", "document_id", "chunk_id", "conversation_id", "config_id",
                     "run_id", "member_id"):  # fmt: skip
            url = url.replace(f"{{{name}}}", str(uuid.uuid4()))
        for method in methods:
            response = await anonymous.request(method.upper(), url)
            assert response.status_code == 401, f"{method} {path}"
            checked += 1
    assert checked >= 30


async def test_search_in_own_base_never_returns_foreign_documents(
    alice: ApiUser, bob: ApiUser
) -> None:
    alice_kb, bob_kb = await alice.create_kb(), await bob.create_kb()
    await alice.upload(alice_kb, "merger.txt", SECRET)
    await bob.upload(bob_kb, "lunch.txt", "Lunch is served at noon in the canteen.")
    for mode in ("dense", "bm25", "hybrid"):
        hits = await bob.search(bob_kb, "merger codename BLUEHERON", mode=mode, rerank=False)
        assert all(hit["filename"] == "lunch.txt" for hit in hits)


async def test_foreign_conversation_cannot_be_continued(alice: ApiUser, bob: ApiUser) -> None:
    kb = await alice.create_kb()
    await alice.upload(kb, "merger.txt", SECRET)
    await alice.client.put(
        f"/api/v1/knowledge-bases/{kb}/members", json={"email": bob.email, "role": "viewer"}
    )
    await alice.client.post(f"/api/v1/knowledge-bases/{kb}/chat", json={"question": "codename?"})
    [talk] = (await alice.client.get(f"/api/v1/knowledge-bases/{kb}/conversations")).json()
    # Even a member of the same knowledge base cannot use someone else's conversation.
    response = await bob.client.post(
        f"/api/v1/knowledge-bases/{kb}/chat",
        json={"question": "codename?", "conversation_id": talk["id"]},
    )
    assert response.status_code == 404
    assert (await bob.client.get(f"/api/v1/conversations/{talk['id']}")).status_code == 404


@pytest.mark.parametrize("stale_index", [False, True])
async def test_restricted_documents_are_hidden_from_members(
    alice: ApiUser, bob: ApiUser, stale_index: bool
) -> None:
    """``stale_index`` simulates a vector index that still marks the document as shared."""
    kb = await alice.create_kb()
    document = await alice.upload(kb, "merger.txt", SECRET)
    await alice.upload(kb, "lunch.txt", "Lunch is served at noon.")
    await alice.client.put(
        f"/api/v1/knowledge-bases/{kb}/members", json={"email": bob.email, "role": "editor"}
    )
    [shared] = [h for h in await bob.search(kb, "merger codename") if "BLUE" in h["text"]]

    doc = document["id"]
    response = await alice.client.patch(f"/api/v1/documents/{doc}", json={"restricted": True})
    assert response.json()["restricted"] is True
    if stale_index:
        await alice.container.store.set_restricted(uuid.UUID(kb), uuid.UUID(doc), False)

    for mode in ("dense", "bm25", "hybrid"):
        for hit in await bob.search(kb, "merger codename BLUEHERON", mode=mode):
            assert hit["filename"] == "lunch.txt"
    chat = await bob.client.post(
        f"/api/v1/knowledge-bases/{kb}/chat", json={"question": "What is the merger codename?"}
    )
    assert "BLUEHERON" not in chat.text
    assert "merger.txt" not in chat.text
    listed = (await bob.client.get(f"/api/v1/knowledge-bases/{kb}/documents")).json()
    assert [d["filename"] for d in listed["items"]] == ["lunch.txt"]
    assert listed["total"] == 1
    assert (await bob.client.get(f"/api/v1/knowledge-bases/{kb}")).json()["document_count"] == 1
    assert (await bob.client.get("/api/v1/knowledge-bases")).json()[0]["document_count"] == 1
    for path in (f"documents/{doc}", f"documents/{doc}/download", f"documents/{doc}/chunks",
                 f"chunks/{shared['chunk_id']}"):  # fmt: skip
        assert (await bob.client.get(f"/api/v1/{path}")).status_code == 404
    assert (await bob.client.delete(f"/api/v1/documents/{doc}")).status_code == 404
    # The owner still sees it.
    assert "BLUEHERON" in (await alice.search(kb, "merger codename"))[0]["text"]


async def test_uploader_keeps_access_to_own_restricted_document(
    alice: ApiUser, bob: ApiUser, make_user: Any
) -> None:
    carol = await make_user("carol")
    kb = await alice.create_kb()
    for member in (bob, carol):
        await alice.client.put(
            f"/api/v1/knowledge-bases/{kb}/members", json={"email": member.email, "role": "editor"}
        )
    await bob.upload(kb, "merger.txt", SECRET, restricted=True)
    assert await bob.search(kb, "merger codename")
    assert await alice.search(kb, "merger codename")
    assert await carol.search(kb, "merger codename") == []


async def test_bm25_statistics_only_use_visible_indexed_passages(
    alice: ApiUser, bob: ApiUser
) -> None:
    kb = await alice.create_kb()
    await alice.client.put(
        f"/api/v1/knowledge-bases/{kb}/members", json={"email": bob.email, "role": "editor"}
    )
    shared = await alice.upload(kb, "shared.txt", "Battery specifications.")
    own = await bob.upload(kb, "own.txt", "Battery replacement instructions.", restricted=True)

    async def scores(user: ApiUser, mode: str) -> list[dict[str, Any]]:
        response = await user.client.post(
            f"/api/v1/knowledge-bases/{kb}/retrieve",
            json={"query": "battery", "overrides": {"mode": mode, "rerank": False}},
        )
        assert response.status_code == 200
        [stage] = [stage for stage in response.json()["stages"] if stage["name"] == "bm25"]
        return list(stage["results"])

    before = await scores(bob, "bm25")
    assert len(before) == 2
    # At this point the owner and Bob see the same indexed corpus.
    reference = await alice.container.store.search(
        uuid.UUID(kb), encode_query("battery"), AccessScope(alice.id, True), 10
    )
    assert {row["chunk_id"]: row["score"] for row in before} == pytest.approx(
        {str(row.id): row.score for row in reference}
    )
    assert before == await scores(bob, "hybrid")
    assert {hit["document_id"] for hit in await bob.search(kb, "battery", mode="bm25")} == {
        shared["id"],
        own["id"],
    }

    hidden = await alice.upload(kb, "hidden.txt", "Battery battery battery.", restricted=True)
    await alice.upload(kb, "unrelated.txt", "Climate measurements.", restricted=True)
    # Even a stale vector visibility flag cannot affect the lexical scores or candidate pool.
    await alice.container.store.set_restricted(uuid.UUID(kb), uuid.UUID(hidden["id"]), False)
    assert await scores(bob, "bm25") == await scores(bob, "hybrid") == before
    assert len(await scores(alice, "bm25")) == 3

    await alice.client.patch(f"/api/v1/documents/{hidden['id']}", json={"restricted": False})
    assert len(await scores(bob, "bm25")) == 3
    await alice.client.patch(f"/api/v1/documents/{hidden['id']}", json={"restricted": True})
    assert await scores(bob, "bm25") == before


async def index_shows(user: ApiUser, kb: str, text: str) -> bool:
    """Whether the vector index alone, without the database check, finds a passage for a member."""
    vector = await user.container.embedder.embed_query(text)
    scope = AccessScope(user.id, sees_restricted=False)
    return bool(await user.container.store.search(uuid.UUID(kb), vector, scope, 10))


async def test_failed_index_update_does_not_restrict_halfway(
    alice: ApiUser, bob: ApiUser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A database that is ahead of the index would let members probe hidden passages."""
    kb = await alice.create_kb()
    await alice.client.put(
        f"/api/v1/knowledge-bases/{kb}/members", json={"email": bob.email, "role": "viewer"}
    )
    url = f"/api/v1/documents/{(await alice.upload(kb, 'merger.txt', SECRET))['id']}"

    async def unreachable(*_: Any) -> None:
        raise ResponseHandlingException(httpx.ConnectError("no route"))

    with monkeypatch.context() as patch:
        patch.setattr(VectorStore, "set_restricted", unreachable)
        response = await alice.client.patch(url, json={"restricted": True})
    assert response.status_code == 503
    assert (await alice.client.get(url)).json()["restricted"] is False

    assert (await alice.client.patch(url, json={"restricted": True})).status_code == 200
    assert not await index_shows(bob, kb, SECRET)
    assert (await alice.client.patch(url, json={"restricted": False})).status_code == 200
    assert await index_shows(bob, kb, SECRET)


async def test_visibility_conflict_keeps_the_index_unchanged(alice: ApiUser, bob: ApiUser) -> None:
    kb = await alice.create_kb()
    await alice.upload(kb, "private.txt", SECRET, restricted=True)
    shared = await alice.upload(kb, "shared.txt", SECRET)
    response = await alice.client.patch(
        f"/api/v1/documents/{shared['id']}", json={"restricted": True}
    )
    assert response.status_code == 409
    assert await index_shows(bob, kb, SECRET)


async def test_restriction_during_ingestion_reaches_the_index_before_publication(
    alice: ApiUser, bob: ApiUser, monkeypatch: pytest.MonkeyPatch
) -> None:
    kb = await alice.create_kb()
    container = alice.container
    embed, set_restricted = container.embedder.embed_documents, VectorStore.set_restricted
    published: list[int] = []

    async def restrict_while_embedding(texts: list[str]) -> list[list[float]]:
        [document] = (await alice.client.get(f"/api/v1/knowledge-bases/{kb}/documents")).json()[
            "items"
        ]
        response = await alice.client.patch(
            f"/api/v1/documents/{document['id']}", json={"restricted": True}
        )
        assert response.status_code == 200
        return await embed(texts)

    async def recorded(store: VectorStore, *args: Any) -> None:
        async with container.sessions() as session:
            published.append(await session.scalar(select(func.count(Chunk.id))) or 0)
        await set_restricted(store, *args)

    monkeypatch.setattr(container.embedder, "embed_documents", restrict_while_embedding)
    monkeypatch.setattr(VectorStore, "set_restricted", recorded)
    document = await alice.upload(kb, "merger.txt", SECRET)
    assert (document["status"], document["restricted"]) == ("ready", True)
    # Once by the request and once by the ingestion job, both before the passages were visible.
    assert published == [0, 0]
    assert not await index_shows(bob, kb, SECRET)


async def test_only_the_owner_sees_the_number_of_dropped_candidates(
    alice: ApiUser, bob: ApiUser
) -> None:
    kb = await alice.create_kb()
    await alice.client.put(
        f"/api/v1/knowledge-bases/{kb}/members", json={"email": bob.email, "role": "editor"}
    )
    document = await alice.upload(kb, "merger.txt", SECRET, restricted=True)
    # An index that still offers a passage the database no longer allows or knows.
    await alice.container.store.set_restricted(uuid.UUID(kb), uuid.UUID(document["id"]), False)
    async with alice.container.sessions.begin() as session:
        await session.execute(update(Document).values(indexed_version=99))
    for user, dropped in ((alice, 1), (bob, 0)):
        response = await user.client.post(
            f"/api/v1/knowledge-bases/{kb}/retrieve",
            json={"query": "merger codename", "overrides": {"mode": "dense"}},
        )
        assert (response.json()["hits"], response.json()["dropped"]) == ([], dropped)


async def test_bm25_statistics_ignore_passages_of_other_versions(alice: ApiUser) -> None:
    kb = await alice.create_kb()
    await alice.upload(kb, "current.txt", "Battery specifications.")

    async def scores() -> list[float]:
        response = await alice.client.post(
            f"/api/v1/knowledge-bases/{kb}/retrieve",
            json={"query": "battery", "overrides": {"mode": "bm25", "rerank": False}},
        )
        return [row["score"] for row in response.json()["stages"][0]["results"]]

    before = await scores()
    other = await alice.upload(kb, "other.txt", "Battery replacement.")
    assert len(await scores()) == 2
    async with alice.container.sessions.begin() as session:
        await session.execute(
            update(Document).where(Document.id == uuid.UUID(other["id"])).values(indexed_version=99)
        )
    assert await scores() == before


async def test_replace_is_denied_if_the_document_was_restricted_meanwhile(
    alice: ApiUser, bob: ApiUser, monkeypatch: pytest.MonkeyPatch
) -> None:
    kb = await alice.create_kb()
    await alice.client.put(
        f"/api/v1/knowledge-bases/{kb}/members", json={"email": bob.email, "role": "editor"}
    )
    url = f"/api/v1/documents/{(await alice.upload(kb, 'merger.txt', SECRET))['id']}"
    read_upload = documents._read_upload

    async def restrict_while_reading(*args: Any) -> Any:
        assert (await alice.client.patch(url, json={"restricted": True})).status_code == 200
        return await read_upload(*args)

    monkeypatch.setattr(documents, "_read_upload", restrict_while_reading)
    response = await bob.client.put(f"{url}/content", files={"file": ("x.txt", b"overwrite")})
    assert response.status_code == 404
    assert (await alice.client.get(f"{url}/download")).text == SECRET


async def test_retrieval_does_not_hold_a_connection_while_searching(
    alice: ApiUser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Searches need a connection of their own. Holding a second one can exhaust the pool."""
    kb = await alice.create_kb()
    await alice.upload(kb, "merger.txt", SECRET)
    engine = alice.container.engine.sync_engine
    in_use, seen = 0, []

    def checkout(*_: Any) -> None:
        nonlocal in_use
        in_use += 1

    def checkin(*_: Any) -> None:
        nonlocal in_use
        in_use -= 1

    search = alice.container.search.search

    async def recorded(*args: Any) -> Any:
        seen.append(in_use)
        return await search(*args)

    monkeypatch.setattr(alice.container.search, "search", recorded)
    event.listen(engine, "checkout", checkout)
    event.listen(engine, "checkin", checkin)
    try:
        assert await alice.search(kb, "merger codename")
    finally:
        event.remove(engine, "checkout", checkout)
        event.remove(engine, "checkin", checkin)
    assert seen == [0]


@pytest.mark.parametrize("restricted", [False, True])
async def test_hidden_copy_does_not_affect_upload(
    alice: ApiUser, bob: ApiUser, restricted: bool
) -> None:
    kb = await alice.create_kb()
    await alice.client.put(
        f"/api/v1/knowledge-bases/{kb}/members", json={"email": bob.email, "role": "editor"}
    )
    hidden = await alice.upload(kb, "hidden.txt", SECRET, restricted=True)
    # An invisible row must not consume Bob's visible-document allowance either.
    bob.container.settings.max_documents_per_kb = 1
    url = f"/api/v1/knowledge-bases/{kb}/documents"
    for duplicate in (False, True):
        response = await bob.client.post(
            url,
            files={"file": ("independent.txt", SECRET.encode())},
            data={"restricted": str(restricted).lower()},
        )
        assert response.status_code == 202
        result = response.json()
        assert result["duplicate"] is duplicate
        assert result["document"]["id"] != hidden["id"]
        assert result["document"]["filename"] == "independent.txt"
        assert result["document"]["restricted"] is restricted
    await bob.settle()
    [own] = (await bob.client.get(url)).json()["items"]
    assert own["id"] == result["document"]["id"]
    assert (await bob.client.get(f"/api/v1/documents/{hidden['id']}")).status_code == 404


async def test_replace_shared_content_ignores_another_uploaders_restricted_copy(
    alice: ApiUser, bob: ApiUser
) -> None:
    kb = await alice.create_kb()
    await alice.client.put(
        f"/api/v1/knowledge-bases/{kb}/members", json={"email": bob.email, "role": "editor"}
    )
    await alice.upload(kb, "hidden.txt", SECRET, restricted=True)
    shared = await alice.upload(kb, "shared.txt", "Shared instructions.")
    url = f"/api/v1/documents/{shared['id']}"
    response = await bob.client.put(
        f"{url}/content", files={"file": ("shared.txt", SECRET.encode())}
    )
    assert (response.status_code, response.json()["version"]) == (202, 2)
    await bob.settle()
    assert (await bob.client.get(f"{url}/download")).text == SECRET
    duplicate = await bob.client.post(
        f"/api/v1/knowledge-bases/{kb}/documents",
        files={"file": ("duplicate.txt", SECRET.encode())},
    )
    assert duplicate.status_code == 202
    assert duplicate.json()["duplicate"] is True
    assert duplicate.json()["document"]["id"] == shared["id"]
    # A duplicate in the destination scope is detectable to the owner, and the move is atomic.
    response = await alice.client.patch(url, json={"restricted": True})
    assert response.status_code == 409
    assert (await bob.client.get(url)).json()["restricted"] is False


async def test_restricted_source_is_hidden_in_saved_conversation(
    alice: ApiUser, bob: ApiUser
) -> None:
    kb = await alice.create_kb()
    document = await alice.upload(kb, "merger.txt", SECRET)
    await alice.client.put(
        f"/api/v1/knowledge-bases/{kb}/members", json={"email": bob.email, "role": "viewer"}
    )
    response = await bob.client.post(
        f"/api/v1/knowledge-bases/{kb}/chat", json={"question": "What is the merger codename?"}
    )
    assert "BLUEHERON" in response.text
    [talk] = (await bob.client.get(f"/api/v1/knowledge-bases/{kb}/conversations")).json()
    url = f"/api/v1/conversations/{talk['id']}"
    assert "BLUEHERON" in (await bob.client.get(url)).text
    changed = await alice.client.patch(
        f"/api/v1/documents/{document['id']}", json={"restricted": True}
    )
    assert changed.status_code == 200
    response = await bob.client.get(url)
    assert response.status_code == 200
    user, assistant = response.json()["messages"]
    assert user["content"] == "What is the merger codename?"
    assert "hidden" in assistant["content"]
    assert assistant["citations"] == []
    assert assistant["metrics"] == {}
    assert "BLUEHERON" not in response.text


async def test_roles(alice: ApiUser, bob: ApiUser) -> None:
    kb = await alice.create_kb()
    document = await alice.upload(kb, "a.txt", "Shared text about pumps.")
    members = f"/api/v1/knowledge-bases/{kb}/members"
    await alice.client.put(members, json={"email": bob.email, "role": "viewer"})
    doc = f"/api/v1/documents/{document['id']}"
    file = {"file": ("b.txt", b"new")}

    assert (await bob.client.get(doc)).status_code == 200
    assert (await bob.client.delete(doc)).status_code == 403
    assert (await bob.client.patch(doc, json={"restricted": True})).status_code == 403
    upload = f"/api/v1/knowledge-bases/{kb}/documents"
    assert (await bob.client.post(upload, files=file)).status_code == 403
    escalation = {"email": bob.email, "role": "editor"}
    assert (await bob.client.put(members, json=escalation)).status_code == 403

    await alice.client.put(members, json=escalation)
    assert (await bob.client.post(upload, files=file)).status_code == 202
    await bob.settle()
    assert (await bob.client.delete(f"/api/v1/knowledge-bases/{kb}")).status_code == 403
    assert (await bob.client.patch(f"/api/v1/knowledge-bases/{kb}", json={})).status_code == 403

    await alice.client.delete(f"{members}/{bob.id}")
    assert (await bob.client.get(doc)).status_code == 404


async def test_index_of_one_base_is_physically_separate(alice: ApiUser, bob: ApiUser) -> None:
    """Even an unrestricted search scope only reaches the collection it names."""
    alice_kb, bob_kb = await alice.create_kb(), await bob.create_kb()
    await alice.upload(alice_kb, "merger.txt", SECRET)
    await bob.upload(bob_kb, "lunch.txt", "Lunch is served at noon.")
    store, embedder = bob.container.store, bob.container.embedder
    vector = await embedder.embed_query(SECRET)
    hits = await store.search(uuid.UUID(bob_kb), vector, AccessScope(bob.id, True), 100)
    assert len(hits) == 1
