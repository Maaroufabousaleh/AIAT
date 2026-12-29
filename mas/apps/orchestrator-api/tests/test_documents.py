"""
Tests for project document endpoints:
  GET /projects/{id}/documents
  GET /projects/{id}/documents/{doc_id}
  GET /projects/{id}/feasibility
  GET /projects/{id}/sprints
"""

from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest
from conftest import NOW_ISO, PROJECT_ID

# ── helpers ───────────────────────────────────────────────────────────────────

DOC_ID = uuid.uuid4()


def _fake_document(doc_type: str = "PDR") -> dict:
    return {
        "id": DOC_ID,
        "project_id": PROJECT_ID,
        "doc_type": doc_type,
        "content": {"summary": "test"},
        "created_at": NOW_ISO,
    }


def _fake_sprint() -> dict:
    return {
        "id": uuid.uuid4(),
        "project_id": PROJECT_ID,
        "sprint_number": 1,
        "status": "IN_PROGRESS",
        "created_at": NOW_ISO,
    }


def _make_storage(
    project=None,
    documents=None,
    document=None,
    feasibility=None,
    sprints=None,
):
    storage = MagicMock()
    storage.get_project = AsyncMock(return_value=project)
    storage.list_documents = AsyncMock(return_value=documents if documents is not None else [])
    storage.get_document = AsyncMock(return_value=document)
    storage.get_latest_document = AsyncMock(return_value=feasibility)
    storage.list_sprints = AsyncMock(return_value=sprints if sprints is not None else [])
    return storage


def _patch_state(storage, controller=None):
    """Directly set app.state attributes."""
    from orchestrator_api.main import app

    app.state.storage = storage
    if controller is not None:
        app.state.controller = controller


# ── GET /projects/{id}/documents ──────────────────────────────────────────────


@pytest.mark.anyio
async def test_list_documents_empty(client):
    """GET /projects/{id}/documents returns empty list when no docs exist."""
    _patch_state(_make_storage(documents=[]))
    resp = await client.get(f"/projects/{PROJECT_ID}/documents")
    assert resp.status_code == 200
    assert resp.json() == []


@pytest.mark.anyio
async def test_list_documents_with_results(client):
    """GET /projects/{id}/documents returns all documents for the project."""
    docs = [_fake_document("PDR"), _fake_document("CDR")]
    _patch_state(_make_storage(documents=docs))

    resp = await client.get(f"/projects/{PROJECT_ID}/documents")
    assert resp.status_code == 200
    assert len(resp.json()) == 2


@pytest.mark.anyio
async def test_list_documents_with_type_filter(client):
    """GET /projects/{id}/documents?doc_type=PDR passes doc_type filter to storage."""
    docs = [_fake_document("PDR")]
    storage = _make_storage(documents=docs)
    _patch_state(storage)

    resp = await client.get(f"/projects/{PROJECT_ID}/documents?doc_type=PDR")
    assert resp.status_code == 200
    storage.list_documents.assert_awaited_once_with(PROJECT_ID, doc_type="PDR")


@pytest.mark.anyio
async def test_list_documents_no_storage_returns_503(client):
    """GET /projects/{id}/documents returns 503 when storage unavailable."""
    _patch_state(None)
    resp = await client.get(f"/projects/{PROJECT_ID}/documents")
    assert resp.status_code == 503


@pytest.mark.anyio
async def test_list_documents_invalid_uuid_returns_422(client):
    """GET /projects/{id}/documents returns 422 for invalid UUID."""
    resp = await client.get("/projects/not-a-uuid/documents")
    assert resp.status_code == 422


# ── GET /projects/{id}/documents/{doc_id} ────────────────────────────────────


@pytest.mark.anyio
async def test_get_document_found(client):
    """GET /projects/{id}/documents/{doc_id} returns document when found."""
    doc = _fake_document("PDR")
    _patch_state(_make_storage(document=doc))

    resp = await client.get(f"/projects/{PROJECT_ID}/documents/{DOC_ID}")
    assert resp.status_code == 200
    data = resp.json()
    assert data["doc_type"] == "PDR"


@pytest.mark.anyio
async def test_get_document_found_with_database_string_project_id(client):
    """Document ownership accepts the string form returned by Postgres rows."""
    doc = _fake_document("SPEC")
    doc["project_id"] = str(PROJECT_ID)
    doc["id"] = str(DOC_ID)
    _patch_state(_make_storage(document=doc))

    resp = await client.get(f"/projects/{PROJECT_ID}/documents/{DOC_ID}")

    assert resp.status_code == 200
    assert resp.json()["project_id"] == str(PROJECT_ID)


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("method", "suffix", "payload"),
    [
        ("post", "revisions", {}),
        ("patch", "status", {"status": "APPROVED"}),
        ("get", "preview", None),
        ("get", "download", None),
    ],
)
async def test_document_mutation_and_body_routes_accept_database_string_project_id(
    client,
    method,
    suffix,
    payload,
):
    """All document ownership gates accept string IDs from storage rows."""
    doc = _fake_document("SPEC")
    doc.update(
        {
            "id": str(DOC_ID),
            "project_id": str(PROJECT_ID),
            "version": 1,
            "content_text": "spec body",
        }
    )
    storage = _make_storage(document=doc)
    if suffix == "revisions":
        storage.create_document_revision = AsyncMock(return_value=doc)
    elif suffix == "status":
        storage.get_document = AsyncMock(side_effect=[doc, doc])
        storage.update_document_status = AsyncMock()
    _patch_state(storage)

    path = f"/projects/{PROJECT_ID}/documents/{DOC_ID}/{suffix}"
    if method == "post":
        resp = await client.post(path, json=payload)
    elif method == "patch":
        resp = await client.patch(path, json=payload)
    else:
        resp = await client.get(path)

    assert resp.status_code == (201 if suffix == "revisions" else 200)


@pytest.mark.anyio
async def test_get_document_not_found(client):
    """GET /projects/{id}/documents/{doc_id} returns 404 when document missing."""
    _patch_state(_make_storage(document=None))

    resp = await client.get(f"/projects/{PROJECT_ID}/documents/{DOC_ID}")
    assert resp.status_code == 404


@pytest.mark.anyio
async def test_get_document_wrong_project(client):
    """GET /projects/{id}/documents/{doc_id} returns 404 when doc belongs to another project."""
    doc = _fake_document("PDR")
    doc["project_id"] = uuid.uuid4()  # different project
    _patch_state(_make_storage(document=doc))

    resp = await client.get(f"/projects/{PROJECT_ID}/documents/{DOC_ID}")
    assert resp.status_code == 404


@pytest.mark.anyio
async def test_get_document_no_storage_returns_503(client):
    """GET /projects/{id}/documents/{doc_id} returns 503 when storage unavailable."""
    _patch_state(None)
    resp = await client.get(f"/projects/{PROJECT_ID}/documents/{DOC_ID}")
    assert resp.status_code == 503


# ── GET /projects/{id}/feasibility ───────────────────────────────────────────


@pytest.mark.anyio
async def test_get_feasibility_found(client):
    """GET /projects/{id}/feasibility returns feasibility report when it exists."""
    doc = _fake_document("FEASIBILITY_REPORT")
    _patch_state(_make_storage(feasibility=doc))

    resp = await client.get(f"/projects/{PROJECT_ID}/feasibility")
    assert resp.status_code == 200
    data = resp.json()
    assert data["doc_type"] == "FEASIBILITY_REPORT"


@pytest.mark.anyio
async def test_get_feasibility_stub_is_not_complete(client):
    """A recovery stub is served but explicitly marked not-complete."""
    doc = _fake_document("FEASIBILITY_REPORT")
    doc["status"] = "STUB_PLACEHOLDER"
    _patch_state(_make_storage(feasibility=doc))

    resp = await client.get(f"/projects/{PROJECT_ID}/feasibility")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "STUB_PLACEHOLDER"
    assert data["is_stub"] is True
    assert data["is_complete"] is False


@pytest.mark.anyio
async def test_get_feasibility_not_found(client):
    """GET /projects/{id}/feasibility returns 404 when no feasibility report."""
    _patch_state(_make_storage(feasibility=None))

    resp = await client.get(f"/projects/{PROJECT_ID}/feasibility")
    assert resp.status_code == 404


@pytest.mark.anyio
async def test_get_feasibility_found_after_aggregate_backstop_creates_report(client):
    """FEASIBILITY_CHECK --all_reviews_in--> creates the report the endpoint serves."""
    from mas_core.workflow import WorkflowEvent, WorkflowTransitionResult
    from mas_core.workflow.states import ProjectState

    docs: list[dict] = []

    async def get_latest_document(project_id, doc_type):
        matches = [d for d in docs if d["doc_type"] == doc_type]
        return matches[-1] if matches else None

    async def create_document(*, project_id, doc_type, created_by, **kwargs):
        document = {
            "id": uuid.uuid4(),
            "project_id": project_id,
            "doc_type": doc_type,
            "status": "DRAFT",
            "created_by": created_by,
            "created_at": NOW_ISO,
        }
        docs.append(document)
        return document

    async def update_document_status(document_id, *, status):
        for document in docs:
            if str(document["id"]) == str(document_id):
                document["status"] = status

    storage = _make_storage(project={"id": PROJECT_ID, "state": "FEASIBILITY_CHECK"})
    storage.get_latest_document = AsyncMock(side_effect=get_latest_document)
    storage.create_document = AsyncMock(side_effect=create_document)
    storage.get_document = AsyncMock(return_value=None)
    storage.update_document_status = AsyncMock(side_effect=update_document_status)

    controller = MagicMock()
    controller.transition = AsyncMock(
        return_value=WorkflowTransitionResult(
            project_id=str(PROJECT_ID),
            prior_state=ProjectState.FEASIBILITY_CHECK,
            event=WorkflowEvent.ALL_REVIEWS_IN,
            next_state=ProjectState.FEASIBILITY_REPORT,
            actor_id="operator",
            context={},
        )
    )
    _patch_state(storage, controller)

    resp = await client.post(
        f"/projects/{PROJECT_ID}/transition",
        json={"event": "all_reviews_in", "actor_id": "exec_ceo", "context": {}},
        headers={"X-API-Key": "test-operator-key"},
    )
    assert resp.status_code == 200
    assert len(docs) == 1
    assert docs[0]["status"] == "APPROVED"

    resp = await client.get(f"/projects/{PROJECT_ID}/feasibility")
    assert resp.status_code == 200
    assert resp.json()["doc_type"] == "FEASIBILITY_REPORT"


@pytest.mark.anyio
async def test_get_feasibility_no_storage_returns_503(client):
    """GET /projects/{id}/feasibility returns 503 when storage unavailable."""
    _patch_state(None)
    resp = await client.get(f"/projects/{PROJECT_ID}/feasibility")
    assert resp.status_code == 503


# ── GET /projects/{id}/sprints ────────────────────────────────────────────────


@pytest.mark.anyio
async def test_get_sprints_empty(client):
    """GET /projects/{id}/sprints returns empty list when no sprints."""
    _patch_state(_make_storage(sprints=[]))

    resp = await client.get(f"/projects/{PROJECT_ID}/sprints")
    assert resp.status_code == 200
    assert resp.json() == []


@pytest.mark.anyio
async def test_get_sprints_with_data(client):
    """GET /projects/{id}/sprints returns all sprints for the project."""
    sprints = [_fake_sprint(), _fake_sprint()]
    _patch_state(_make_storage(sprints=sprints))

    resp = await client.get(f"/projects/{PROJECT_ID}/sprints")
    assert resp.status_code == 200
    assert len(resp.json()) == 2


@pytest.mark.anyio
async def test_get_sprints_no_storage_returns_503(client):
    """GET /projects/{id}/sprints returns 503 when storage unavailable."""
    _patch_state(None)
    resp = await client.get(f"/projects/{PROJECT_ID}/sprints")
    assert resp.status_code == 503
