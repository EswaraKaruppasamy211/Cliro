# CLIRO Phase 3: Document Intelligence and RAG

## Architecture

Phase 3 adds document intelligence to the active Python backend and the existing Knowledge Hub.

- `backend/python/document_intelligence.py`: upload validation, TXT/PDF extraction, cleaning, chunking, embeddings, index storage, cosine retrieval, and deletion.
- `backend/python/cliro_backend.py`: document status, cloud-sharing, upload, question, and deletion API routes.
- `frontend/src/KnowledgeHub.tsx`: PDF/TXT upload, document selection, local/cloud provider choice, source references, and document questions.
- `frontend/src/cliro-2060.css`: compact additions consistent with the existing Knowledge Hub.

No vector database or external embedding service was introduced. The existing Ollama runtime is used for local embeddings and answers.

## RAG Workflow

1. The user uploads a PDF or UTF-8 TXT file.
2. The backend validates extension, size, and content.
3. PDF pages are extracted individually with page numbers.
4. TXT content is decoded as UTF-8.
5. Text is cleaned and split into bounded chunks.
6. Each chunk is embedded with Ollama `nomic-embed-text:latest`.
7. Chunk metadata and vectors are stored locally.
8. A question is embedded locally.
9. Cosine similarity selects relevant chunks.
10. Retrieved context is sent to Ollama or, with explicit consent, OpenAI.
11. The answer includes document name/page references.

## Storage Design

Documents are stored outside the repository:

- Windows: `%LOCALAPPDATA%\CLIRO\documents`
- Other platforms: `~/.local/share/cliro/documents`

Folders:

- `documents/files/`: uploaded original files
- `documents/index/`: chunk JSON with embeddings
- `documents/documents.json`: document registry and cloud-sharing state

Files use a random UUID and are never named directly from uploaded paths. Safe file writes use temporary `.tmp` files and `os.replace`.

## Upload Limits

- PDF and TXT only
- Maximum upload size: 20 MB
- Maximum extracted text: 1,000,000 characters
- Maximum chunks per document: 800
- Maximum upload request: 21 MB

Executable, binary, empty, and invalid files are rejected.

## PDF and TXT Processing

PDF extraction uses `pypdf`. Text is extracted page by page and preserves page numbers.

Scanned/image-only PDFs cannot be OCRed in this build. CLIRO reports OCR unavailable and rejects the document with a clear missing-text result rather than inventing content.

TXT files require valid UTF-8. Tamil and English Unicode text is preserved. Invalid decoding and binary content are rejected safely.

## Chunking and Embeddings

- Chunk target: 1,400 characters
- Overlap: 180 characters
- Chunk metadata: document ID, name, page number, chunk index, text, embedding model, and vector
- Embedding model: `nomic-embed-text:latest`
- Ollama endpoint: `/api/embed`

If Ollama embedding is unavailable, CLIRO uses a deterministic local hash fallback with `cliro-local-hash-v1` metadata. The fallback is not presented as a semantic model; it provides bounded lexical similarity while local embedding recovery is unavailable.

No embedding model or large package is downloaded by the application.

## Retrieval

- Cosine similarity
- Default top-K: 5
- Maximum top-K: 20
- Default similarity threshold: 0.12
- Duplicate chunks are removed by normalized text hash
- Retrieved context is limited to relevant selected documents

Retrieved sources include document ID, document name, page number when available, chunk index, and similarity.

## Answering Rules

Document prompts require the model to:

- Answer only from retrieved text
- Say when the information is unavailable
- Separate document facts from general explanation
- Include document and page references
- Avoid inventing document facts

Without matching chunks, CLIRO returns an explicit missing-information response and does not call the language model.

## API Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/documents/status` | Cloud-sharing, OCR, embedding, and document count status |
| POST | `/api/documents/status` | Explicitly enable or disable document cloud sharing |
| GET | `/api/documents` | List uploaded documents |
| POST | `/api/documents/upload` | Upload and index a PDF or TXT multipart file |
| POST | `/api/documents/ask` | Retrieve chunks and answer a question |
| DELETE | `/api/documents/:id` | Delete a document and its index |

Document question JSON:

```json
{
  "question": "Summarize this document",
  "documentIds": ["optional-document-id"],
  "provider": "OLLAMA"
}
```

Existing Memory, Personal Manager, chat, project, voice, and system endpoints remain unchanged.

## Privacy and Cloud Sharing

- Embedding generation is local with Ollama.
- Document uploads and extracted text remain in local application data.
- OpenAI receives document context only when document cloud sharing is explicitly enabled.
- Ollama remains the default document-answer provider.
- OpenAI configuration remains backend-only.
- API keys are never returned or sent to the frontend.
- Uploaded documents are untrusted and are never executed.

## Frontend Integration

The existing Knowledge Hub now includes:

- PDF/TXT upload
- Upload/index status
- Uploaded document list
- Document selection
- Document deletion
- Ollama/OpenAI provider selection
- Cloud-sharing checkbox
- Document question text area
- Source references and page numbers
- Missing-information notice

The holographic command-center interface is preserved.

## Dependencies

New Python dependency:

- `pypdf>=5,<6`

No frontend dependency was added.

## Tests

Test coverage includes:

- TXT upload and UTF-8 extraction
- Tamil and English text
- Invalid/empty/binary upload rejection
- Invalid UTF-8 rejection
- Chunking and page/chunk metadata
- Cosine similarity
- Duplicate chunk prevention
- Retrieved source metadata
- Bounded retrieval
- Cloud-sharing defaults
- Document deletion
- Corrupt registry protection
- Missing-text/scanned PDF result
- Local hash fallback without Ollama
- Gateway document status and cloud-sharing API

Run Python tests:

```powershell
Set-Location E:\PR\Cliro\backend
..\.venv\Scripts\python.exe -m unittest discover -s python
```

Run frontend:

```powershell
Set-Location E:\PR\Cliro\frontend
npm run build
npm run lint
node --test test/*.test.mjs
```

Verified results:

- Document-intelligence unit tests: 13 passed
- Complete Python backend suite: 146 passed
- Frontend production build: passed
- Frontend lint: no errors; existing React warnings plus new KnowledgeHub effect warning
- Frontend Node suite: 37 passed and the known stale `D:\CLIROProjects` test remained failed
- Gateway document status and cloud-sharing tests passed

## Known Limitations

- OCR is unavailable.
- PDF text extraction depends on embedded text.
- Scanned PDFs are reported as unavailable rather than falsely indexed.
- Embedding availability and Ollama availability are not guaranteed at every application start.
- Hash fallback retrieval is lexical, not as semantically strong as Nomic embeddings.
- Cloud sharing is controlled globally, not per document.
- Document answer quality depends on model and retrieval relevance.
- No vector database or cross-device synchronization is used.

## Performance

- Upload files are bounded to 20 MB.
- Chunking is bounded to 800 chunks.
- Retrieval is bounded to top-K 20.
- Ollama embedding requests are sequential.
- Index and source JSON are loaded only for requested documents.
- Large document text is bounded before chunk storage.
