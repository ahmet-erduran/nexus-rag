"""Qdrant access.

Each knowledge base has its own collection. That gives a hard isolation boundary and makes
deletion a single call. Points carry ids
and access metadata only; passage text stays in PostgreSQL.
"""

import asyncio
import uuid
from dataclasses import dataclass

import httpx
from qdrant_client import AsyncQdrantClient
from qdrant_client import models as qm
from qdrant_client.http.exceptions import ResponseHandlingException

from nexus_rag.config import Settings
from nexus_rag.errors import SearchUnavailableError
from nexus_rag.retrieval.bm25 import SparseEncoding

DENSE = "dense"
SPARSE = "bm25"
UPSERT_BATCH = 128
RETRY_DELAY = 0.5


@dataclass(slots=True, frozen=True)
class AccessScope:
    """Who is searching. ``sees_restricted`` is true for the knowledge base owner."""

    user_id: uuid.UUID
    sees_restricted: bool


@dataclass(slots=True, frozen=True)
class VectorPoint:
    id: uuid.UUID
    document_id: uuid.UUID
    version: int
    restricted: bool
    uploader_id: uuid.UUID | None
    dense: list[float]
    sparse: SparseEncoding


@dataclass(slots=True, frozen=True)
class ScoredId:
    id: uuid.UUID
    score: float


def create_vector_store(
    client: AsyncQdrantClient, settings: Settings, *, evaluation: bool = False
) -> "VectorStore":
    # Embedded Qdrant ignores payload indexes and warns about them.
    return VectorStore(
        client,
        payload_indexes=settings.qdrant_url.startswith("http") and not evaluation,
        evaluation=evaluation,
    )


def create_qdrant_client(settings: Settings) -> AsyncQdrantClient:
    url = settings.qdrant_url
    if url == ":memory:":
        return AsyncQdrantClient(location=":memory:")
    if url.startswith(("http://", "https://")):
        key = settings.qdrant_api_key.get_secret_value() if settings.qdrant_api_key else None
        return AsyncQdrantClient(url=url, api_key=key, timeout=30)
    return AsyncQdrantClient(path=url)


class VectorStore:
    def __init__(
        self, client: AsyncQdrantClient, *, payload_indexes: bool = True, evaluation: bool = False
    ) -> None:
        self._client = client
        self._payload_indexes = payload_indexes
        self._evaluation = evaluation

    @staticmethod
    def collection(knowledge_base_id: uuid.UUID) -> str:
        return f"kb_{knowledge_base_id.hex}"

    def collection_name(self, collection_id: uuid.UUID) -> str:
        return f"eval_{collection_id.hex}" if self._evaluation else self.collection(collection_id)

    async def ensure_collection(self, knowledge_base_id: uuid.UUID, dimension: int) -> None:
        name = self.collection_name(knowledge_base_id)
        if await self._client.collection_exists(name):
            return
        try:
            await self._client.create_collection(
                name,
                vectors_config={
                    DENSE: qm.VectorParams(size=dimension, distance=qm.Distance.COSINE)
                },
                sparse_vectors_config={SPARSE: qm.SparseVectorParams(modifier=qm.Modifier.IDF)},
            )
        except Exception:
            # Two workers may race on the first document of a knowledge base.
            if not await self._client.collection_exists(name):
                raise
            return
        if not self._payload_indexes:
            return
        for field, schema in (
            ("document_id", qm.PayloadSchemaType.KEYWORD),
            ("uploader_id", qm.PayloadSchemaType.KEYWORD),
            ("restricted", qm.PayloadSchemaType.BOOL),
        ):
            await self._client.create_payload_index(name, field, field_schema=schema)

    async def drop_collection(self, knowledge_base_id: uuid.UUID) -> None:
        await self._client.delete_collection(self.collection_name(knowledge_base_id))

    async def point_count(self, collection_id: uuid.UUID) -> int:
        result = await self._client.count(self.collection_name(collection_id), exact=True)
        return result.count

    async def upsert(self, knowledge_base_id: uuid.UUID, points: list[VectorPoint]) -> None:
        for start in range(0, len(points), UPSERT_BATCH):
            await self._client.upsert(
                self.collection_name(knowledge_base_id),
                points=[
                    qm.PointStruct(
                        id=str(point.id),
                        vector={
                            DENSE: point.dense,
                            SPARSE: qm.SparseVector(
                                indices=point.sparse.indices, values=point.sparse.values
                            ),
                        },
                        payload={
                            "document_id": str(point.document_id),
                            "version": point.version,
                            "restricted": point.restricted,
                            "uploader_id": str(point.uploader_id) if point.uploader_id else None,
                        },
                    )
                    for point in points[start : start + UPSERT_BATCH]
                ],
                wait=True,
            )

    async def delete_document(
        self,
        knowledge_base_id: uuid.UUID,
        document_id: uuid.UUID,
        *,
        before_version: int | None = None,
        only_version: int | None = None,
    ) -> None:
        name = self.collection_name(knowledge_base_id)
        if not await self._client.collection_exists(name):
            return
        conditions = [_document(document_id)]
        if before_version is not None:
            conditions.append(qm.FieldCondition(key="version", range=qm.Range(lt=before_version)))
        if only_version is not None:
            conditions.append(
                qm.FieldCondition(key="version", match=qm.MatchValue(value=only_version))
            )
        selector = qm.Filter(must=conditions)
        await self._client.delete(
            name, points_selector=qm.FilterSelector(filter=selector), wait=True
        )

    async def set_restricted(
        self, knowledge_base_id: uuid.UUID, document_id: uuid.UUID, restricted: bool
    ) -> None:
        name = self.collection_name(knowledge_base_id)
        if not await self._client.collection_exists(name):
            return
        await self._client.set_payload(
            name,
            payload={"restricted": restricted},
            points=qm.Filter(must=[_document(document_id)]),
            wait=True,
        )

    async def search(
        self,
        knowledge_base_id: uuid.UUID,
        query: list[float] | SparseEncoding,
        scope: AccessScope,
        limit: int,
    ) -> list[ScoredId]:
        if isinstance(query, SparseEncoding) and not scope.sees_restricted:
            raise ValueError("Scope-filtered search requires visibility-scoped BM25 statistics")
        name = self.collection_name(knowledge_base_id)
        try:
            try:
                return await self._search(name, query, scope, limit)
            except ResponseHandlingException as exc:
                if not isinstance(exc.source, httpx.ConnectError):
                    raise
                # A dropped connection or a short name resolution failure is often over quickly.
                await asyncio.sleep(RETRY_DELAY)
                return await self._search(name, query, scope, limit)
        except ResponseHandlingException as exc:
            # Raised for connection problems and timeouts.
            raise SearchUnavailableError(
                "The search index is unavailable. Try again in a moment"
            ) from exc

    async def _search(
        self, name: str, query: list[float] | SparseEncoding, scope: AccessScope, limit: int
    ) -> list[ScoredId]:
        if isinstance(query, SparseEncoding) and not query.indices:
            return []
        if not await self._client.collection_exists(name):
            return []
        sparse = isinstance(query, SparseEncoding)
        response = await self._client.query_points(
            name,
            query=(
                qm.SparseVector(indices=query.indices, values=query.values)
                if isinstance(query, SparseEncoding)
                else query
            ),
            using=SPARSE if sparse else DENSE,
            query_filter=_visibility(scope),
            limit=limit,
            with_payload=False,
        )
        return [ScoredId(uuid.UUID(str(p.id)), p.score) for p in response.points]


def _document(document_id: uuid.UUID) -> qm.FieldCondition:
    return qm.FieldCondition(key="document_id", match=qm.MatchValue(value=str(document_id)))


def _visibility(scope: AccessScope) -> qm.Filter | None:
    if scope.sees_restricted:
        return None
    return qm.Filter(
        should=[
            qm.FieldCondition(key="restricted", match=qm.MatchValue(value=False)),
            qm.FieldCondition(key="uploader_id", match=qm.MatchValue(value=str(scope.user_id))),
        ]
    )
