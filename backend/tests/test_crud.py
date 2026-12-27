import io

import pytest
from conftest import register, unique_email

pytestmark = pytest.mark.db


async def test_chatbot_crud_and_tenant_isolation(client):
    headers = await register(client, unique_email("cb_owner"))
    create = await client.post(
        "/api/v1/chatbots",
        headers=headers,
        json={"name": "Support Bot", "instructions": "Help customers.", "access_type": "restricted",
              "allowed_emails": ["Friend@Example.com"], "welcome_message": "Hi! Ask me anything."},
    )
    assert create.status_code == 201
    cb = create.json()
    assert cb["allowed_emails"] == ["friend@example.com"]
    assert cb["welcome_message"] == "Hi! Ask me anything."

    listed = (await client.get("/api/v1/chatbots", headers=headers)).json()
    assert any(c["id"] == cb["id"] for c in listed)

    updated = await client.put(f"/api/v1/chatbots/{cb['id']}", headers=headers, json={"name": "Updated Bot"})
    assert updated.status_code == 200 and updated.json()["name"] == "Updated Bot"
    assert updated.json()["access_type"] == "restricted"

    other = await register(client, unique_email("cb_other"))
    assert (await client.get(f"/api/v1/chatbots/{cb['id']}", headers=other)).status_code == 404
    assert (await client.put(f"/api/v1/chatbots/{cb['id']}", headers=other, json={"name": "x"})).status_code == 404
    assert (await client.delete(f"/api/v1/chatbots/{cb['id']}", headers=other)).status_code == 404

    assert (await client.delete(f"/api/v1/chatbots/{cb['id']}", headers=headers)).status_code == 204
    assert (await client.get(f"/api/v1/chatbots/{cb['id']}", headers=headers)).status_code == 404


async def test_api_key_lifecycle_and_delete_with_keys(client):
    headers = await register(client, unique_email("key_owner"))
    cb_id = (await client.post("/api/v1/chatbots", headers=headers, json={"name": "Key Bot"})).json()["id"]

    created = await client.post(f"/api/v1/chatbots/{cb_id}/keys", headers=headers, json={"key_name": "Dev"})
    assert created.status_code == 201
    key = created.json()
    assert key["plaintext_key"].startswith("sk_")
    assert key["key_prefix"] == key["plaintext_key"][:9]

    keys = (await client.get(f"/api/v1/chatbots/{cb_id}/keys", headers=headers)).json()
    listed = next(k for k in keys if k["id"] == key["id"])
    assert listed["plaintext_key"] is None

    assert (await client.delete(f"/api/v1/chatbots/{cb_id}/keys/{key['id']}", headers=headers)).status_code == 204
    keys = (await client.get(f"/api/v1/chatbots/{cb_id}/keys", headers=headers)).json()
    assert next(k for k in keys if k["id"] == key["id"])["is_active"] is False

    # A chatbot that still has API keys can be deleted (keys are removed with it).
    assert (await client.delete(f"/api/v1/chatbots/{cb_id}", headers=headers)).status_code == 204


async def test_document_upload_list_delete_and_storage_accounting(client):
    headers = await register(client, unique_email("doc_owner"))
    cb_id = (await client.post("/api/v1/chatbots", headers=headers, json={"name": "Doc Bot"})).json()["id"]

    content = b"Sample text document for RAG ingestion."
    files = {"file": ("test.txt", io.BytesIO(content), "text/plain")}
    upload = await client.post(f"/api/v1/chatbots/{cb_id}/documents", headers=headers, files=files)
    assert upload.status_code == 201
    doc = upload.json()
    assert doc["file_type"] == "txt" and doc["size_bytes"] == len(content)

    me = (await client.get("/api/v1/auth/me", headers=headers)).json()
    assert me["storage_used_bytes"] == len(content)

    listed = (await client.get(f"/api/v1/chatbots/{cb_id}/documents", headers=headers)).json()
    assert any(d["id"] == doc["id"] for d in listed)

    assert (await client.delete(f"/api/v1/chatbots/{cb_id}/documents/{doc['id']}", headers=headers)).status_code == 204
    me = (await client.get("/api/v1/auth/me", headers=headers)).json()
    assert me["storage_used_bytes"] == 0


async def test_document_limit_per_chatbot(client, admin_headers, restore_platform_settings):
    put = await client.put("/api/v1/admin/settings", headers=admin_headers, json={"max_documents_per_chatbot": 1})
    assert put.status_code == 200
    headers = await register(client, unique_email("limit"))
    cb_id = (await client.post("/api/v1/chatbots", headers=headers, json={"name": "Limit Bot"})).json()["id"]
    url = f"/api/v1/chatbots/{cb_id}/documents"
    first = await client.post(url, headers=headers, files={"file": ("a.txt", b"first doc", "text/plain")})
    assert first.status_code == 201
    second = await client.post(url, headers=headers, files={"file": ("b.txt", b"second doc", "text/plain")})
    assert second.status_code == 400
    assert "limit" in second.json()["detail"].lower()
