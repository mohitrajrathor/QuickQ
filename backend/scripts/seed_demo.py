"""Seed the public "QuickQ Assistant" demo chatbot from eval/datasets/quickq_kb/*.md.

Idempotent: re-running reuses the demo owner and chatbot, skips unchanged documents and
re-ingests only documents whose content changed (or all of them with --reingest).
Ingestion runs synchronously in this process (no Celery needed) against DATABASE_URL.
The schema must already exist (run `alembic upgrade head` first).

Usage (from backend/):
    uv run python -m scripts.seed_demo                 # seed / update
    uv run python -m scripts.seed_demo --dry-run       # show what would happen
    DEMO_OWNER_EMAIL=demo@example.com uv run python -m scripts.seed_demo --reingest
"""
import argparse
import asyncio
import hashlib
import json
import os
import secrets
import sys
from dataclasses import dataclass
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))  # allow `python scripts/seed_demo.py` as well as `-m scripts.seed_demo`
_REPO_KB_DIR = REPO_ROOT / "eval" / "datasets" / "quickq_kb"
_IMAGE_KB_DIR = BACKEND_DIR / "demo_kb"  # baked into the Docker image via the `demo_kb` build context
DEFAULT_KB_DIR = Path(os.getenv("DEMO_KB_DIR") or (_REPO_KB_DIR if _REPO_KB_DIR.is_dir() else _IMAGE_KB_DIR))
DEMO_CHATBOT_NAME = "QuickQ Assistant"
DEFAULT_OWNER_EMAIL = "demo@quickq.app"

DEMO_INSTRUCTIONS = (
    "You are QuickQ Assistant, the official product assistant for QuickQ, a multi-tenant SaaS "
    "platform for building RAG chatbots over your own documents. Help visitors understand what "
    "QuickQ does, how to set it up, how the API, rate limits, guardrails, agentic mode and "
    "evaluation work, and how to troubleshoot problems. Be friendly, precise and concise: lead "
    "with the direct answer, then add short steps or bullet points when they help. Quote exact "
    "endpoint paths, setting names and defaults when relevant. If the documentation does not "
    "cover a question, say so plainly instead of guessing."
)
DEMO_WELCOME = (
    "Hi! I'm QuickQ Assistant. Ask me anything about QuickQ: creating chatbots, uploading "
    "documents, the chat API and rate limits, guardrails, or standard vs agentic mode. "
    "Every answer cites the docs it came from."
)


@dataclass
class KbDoc:
    filename: str
    content: bytes

    @property
    def digest(self) -> str:
        return hashlib.sha256(self.content).hexdigest()


def load_kb(kb_dir: Path) -> list[KbDoc]:
    files = sorted(kb_dir.glob("*.md"))
    if not files:
        raise SystemExit(f"No .md files found in {kb_dir}")
    return [KbDoc(filename=path.name, content=path.read_bytes()) for path in files]


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Seed the public QuickQ Assistant demo chatbot.")
    parser.add_argument("--kb-dir", type=Path, default=DEFAULT_KB_DIR, help="Folder of .md knowledge base files")
    parser.add_argument("--owner-email", default=os.getenv("DEMO_OWNER_EMAIL", DEFAULT_OWNER_EMAIL),
                        help="Demo owner account (env DEMO_OWNER_EMAIL)")
    parser.add_argument("--name", default=DEMO_CHATBOT_NAME, help="Chatbot name")
    parser.add_argument("--reingest", action="store_true", help="Re-ingest every document even if unchanged")
    parser.add_argument("--reset-password", action="store_true",
                        help="Generate and print a new password for an existing demo owner")
    parser.add_argument("--dry-run", action="store_true", help="Only list the KB and planned actions; no DB access")
    parser.add_argument("--output-json", type=Path, help="Write {chatbot_id, owner_email} to this file")
    return parser.parse_args(argv)


def _say(message: str) -> None:
    sys.stdout.write(message + "\n")
    sys.stdout.flush()


def dry_run(args: argparse.Namespace, docs: list[KbDoc]) -> None:
    _say(f"[dry-run] owner: {args.owner_email}")
    _say(f"[dry-run] chatbot: {args.name!r} (public)")
    for doc in docs:
        _say(f"[dry-run] document: {doc.filename} ({len(doc.content)} bytes, sha256 {doc.digest[:12]})")
    _say(f"[dry-run] {len(docs)} documents would be ingested synchronously into DATABASE_URL")


async def ensure_owner(db, email: str, reset_password: bool = False):
    from sqlmodel import select

    from app.core.security import hash_password
    from app.models.user import User

    email = email.strip().lower()
    user = (await db.execute(select(User).where(User.email == email))).scalars().first()
    if user and not reset_password:
        _say(f"Demo owner exists: {email} (use --reset-password to issue a new password)")
        return user
    password = secrets.token_urlsafe(18)
    if user is None:
        user = User(email=email, password_hash=hash_password(password))
    else:
        user.password_hash = hash_password(password)
    db.add(user)
    await db.commit()
    await db.refresh(user)
    # Printed once on purpose so the operator can sign in as the demo owner; it is never stored in plaintext.
    _say(f"Demo owner {email} password: {password}")
    _say("  (store it now; it will not be shown again)")
    return user


async def ensure_chatbot(db, owner, name: str):
    from sqlmodel import select

    from app.models.chatbot import Chatbot

    statement = select(Chatbot).where(Chatbot.user_id == owner.id, Chatbot.name == name)
    chatbot = (await db.execute(statement)).scalars().first()
    if chatbot is None:
        chatbot = Chatbot(user_id=owner.id, name=name)
        _say(f"Creating chatbot {name!r}")
    chatbot.instructions = DEMO_INSTRUCTIONS
    chatbot.access_type = "public"
    chatbot.allowed_emails = []
    chatbot.is_active = True
    if "welcome_message" in type(chatbot).model_fields:
        chatbot.welcome_message = DEMO_WELCOME
    db.add(chatbot)
    await db.commit()
    await db.refresh(chatbot)
    return chatbot


async def _existing_documents(db, chatbot_id) -> dict:
    from sqlmodel import select

    from app.models.document import Document

    rows = (await db.execute(select(Document).where(Document.chatbot_id == chatbot_id))).scalars().all()
    return {doc.filename: doc for doc in rows}


async def _stored_digest(db, document) -> str | None:
    """sha256 of the stored chunk texts, compared with the chunks the current file would produce."""
    from sqlmodel import select

    from app.models.chunk import Chunk

    rows = await db.execute(select(Chunk.content).where(Chunk.document_id == document.id).order_by(Chunk.chunk_index))
    joined = "\n".join(rows.scalars().all())
    return hashlib.sha256(joined.encode("utf-8")).hexdigest() if joined else None


def _expected_digest(doc: KbDoc) -> str:
    from app.services.ingestion.chunker import chunk_text
    from app.services.ingestion.extractor import extract

    chunks = chunk_text(extract(doc.content, "md"))
    return hashlib.sha256("\n".join(chunks).encode("utf-8")).hexdigest()


async def _delete_document(db, owner, document) -> None:
    from sqlmodel import delete

    from app.models.chunk import Chunk

    await db.execute(delete(Chunk).where(Chunk.document_id == document.id))
    owner.storage_used_bytes = max(0, owner.storage_used_bytes - document.size_bytes)
    db.add(owner)
    await db.delete(document)
    await db.commit()


async def _ingest(db, owner, chatbot, doc: KbDoc) -> str:
    from app.models.document import Document
    from app.tasks.ingest_task import _process_ingestion

    document = Document(chatbot_id=chatbot.id, filename=doc.filename, file_type="md",
                        size_bytes=len(doc.content), status="pending")
    db.add(document)
    owner.storage_used_bytes += len(doc.content)
    db.add(owner)
    await db.commit()
    await db.refresh(document)
    await _process_ingestion(document.id, doc.content)
    await db.refresh(document)
    if document.status != "ready":
        raise SystemExit(f"Ingestion failed for {doc.filename}: {document.error_message}")
    return document.status


async def sync_documents(db, owner, chatbot, docs: list[KbDoc], reingest: bool) -> dict[str, int]:
    existing = await _existing_documents(db, chatbot.id)
    counts = {"ingested": 0, "unchanged": 0, "removed": 0}
    wanted = {doc.filename for doc in docs}
    for filename, document in existing.items():
        if filename not in wanted:
            await _delete_document(db, owner, document)
            counts["removed"] += 1
    for doc in docs:
        current = existing.get(doc.filename)
        if current is not None and not reingest and current.status == "ready":
            if await _stored_digest(db, current) == _expected_digest(doc):
                counts["unchanged"] += 1
                continue
        if current is not None:
            await _delete_document(db, owner, current)
        await _ingest(db, owner, chatbot, doc)
        counts["ingested"] += 1
        _say(f"  ingested {doc.filename}")
    return counts


async def seed(args: argparse.Namespace, docs: list[KbDoc]) -> str:
    from app.core.database import AsyncSessionLocal

    async with AsyncSessionLocal() as db:
        owner = await ensure_owner(db, args.owner_email, args.reset_password)
        chatbot = await ensure_chatbot(db, owner, args.name)
        counts = await sync_documents(db, owner, chatbot, docs, args.reingest)
        _say(f"Documents: {counts['ingested']} ingested, {counts['unchanged']} unchanged, {counts['removed']} removed")
        return str(chatbot.id)


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    docs = load_kb(args.kb_dir)
    if args.dry_run:
        dry_run(args, docs)
        return
    chatbot_id = asyncio.run(seed(args, docs))
    _say(f"Demo chatbot id: {chatbot_id}")
    _say(f"VITE_DEMO_CHATBOT_ID={chatbot_id}")
    if args.output_json:
        args.output_json.write_text(json.dumps({"chatbot_id": chatbot_id, "owner_email": args.owner_email}))


if __name__ == "__main__":
    main()
