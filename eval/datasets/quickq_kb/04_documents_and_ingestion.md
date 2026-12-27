# Documents and Ingestion

A chatbot answers questions using the documents in its knowledge base. This page explains which sources are supported and what happens after you upload one.

## Supported sources

| Source | How to add | Notes |
| --- | --- | --- |
| PDF (`.pdf`) | File upload | The PDF must have a text layer. Scanned or image-only PDFs are not supported and fail with an error explaining that no extractable text was found. |
| Word (`.docx`) | File upload | Paragraph text and table rows are extracted. Legacy `.doc` files are not supported. |
| Plain text (`.txt`) | File upload | Decoded as UTF-8, with a Latin-1 fallback. |
| Markdown (`.md`) | File upload | Treated as plain text. |
| Web page | Paste a URL | QuickQ downloads the page and extracts its readable text. |

Any other file extension is rejected with HTTP 400 and the message "Unsupported file type. Allowed: PDF, DOCX, TXT, MD." QuickQ also checks that the file content matches its extension (for example, a PDF must start with the PDF signature), and empty files are rejected.

Uploads go to `POST /api/v1/chatbots/{chatbot_id}/documents` as multipart form data, with either a `file` field or a `source_url` field. At least one of the two is required.

## Upload and storage limits

- **Per file**: a single upload can be at most 10 MB by default (`MAX_UPLOAD_MB`). Larger files are rejected with HTTP 413 "File is too large".
- **Per user**: each account has a total storage quota of 25 MB by default (`MAX_STORAGE_PER_USER_MB`) across all of its chatbots. When an upload would exceed the quota, the request fails with HTTP 400 "Storage limit exceeded". Deleting a document frees its space.
- **Per chatbot**: the platform administrator sets a maximum number of documents per chatbot (`max_documents_per_chatbot`, 50 by default). Uploading beyond it fails with "Document limit reached".
- **URLs**: only public web addresses are accepted. URLs that point to private or internal network addresses are rejected for security reasons.

## The ingestion pipeline

After the upload request returns, ingestion continues in the background on a Celery worker, so large documents never block the API. Each document goes through these stages:

1. **Extract**: text is pulled out of the PDF, DOCX, TXT/Markdown file or web page. PDF page numbers are kept so answers can cite the page.
2. **Chunk**: the text is split with a recursive character splitter into chunks of about 512 characters with a 50-character overlap between neighbouring chunks. The splitter prefers to break at paragraph boundaries, then lines, then sentences, so chunks stay readable.
3. **Embed**: each chunk is converted into a 384-dimensional vector by the local `BAAI/bge-small-en-v1.5` embedding model. Vectors are normalized so cosine similarity can be used.
4. **Store**: chunks and their vectors are written to the `chunks` table in PostgreSQL with pgvector. An HNSW index makes similarity search fast, and a full-text index on the chunk text powers keyword search.

## Document statuses

| Status | Meaning |
| --- | --- |
| `pending` | The document was accepted and is waiting for a worker. |
| `processing` | A worker is extracting, chunking and embedding the document. |
| `ready` | The document is indexed and is used when answering questions. |
| `failed` | Ingestion failed. The `error_message` field explains why, for example a scanned PDF. |

The frontend polls the document list to show status updates; you do not need to refresh the page.

## How retrieval uses your documents

When a question arrives, QuickQ embeds the question (with the BGE query instruction prefix) and runs two searches over the chatbot's chunks: a dense vector search using cosine similarity and a keyword search using PostgreSQL full-text ranking. The two result lists are merged with Reciprocal Rank Fusion. When reranking is enabled, a cross-encoder reranker reorders the merged candidates, and the best `top_k` chunks (5 by default) are passed to the LLM as numbered sources.

## Updating and deleting documents

There is no in-place edit. To update a document, delete it and upload the new version. Deleting a document removes the document record and all of its chunks, so the chatbot immediately stops citing it.

## Tips for better answers

- Prefer clean, text-based files over scans or slide decks with little text.
- Use descriptive headings; chunks that contain a heading are easier to retrieve.
- Split very broad documents into focused documents, one topic each.
- Remove outdated documents so the chatbot does not cite stale information.
