from __future__ import annotations

import hashlib
import json
import math
import os
import re
from pathlib import Path
from typing import Any, Iterable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import uuid4
from datetime import datetime, timezone

from pypdf import PdfReader


MAX_UPLOAD_BYTES = 20 * 1024 * 1024
MAX_TEXT_CHARS = 1_000_000
CHUNK_CHARS = 1400
CHUNK_OVERLAP = 180
MAX_CHUNKS = 800
TOP_K = 5
SIMILARITY_THRESHOLD = 0.12
ALLOWED_SUFFIXES = {".pdf", ".txt"}


class DocumentError(RuntimeError):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def document_root() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    if base:
        return Path(base) / "CLIRO" / "documents"
    return Path.home() / ".local" / "share" / "cliro" / "documents"


def clean_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[^\S\n]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def chunk_text(text: str, page_number: int | None = None) -> list[dict[str, Any]]:
    text = clean_text(text)
    if not text:
        return []
    chunks: list[dict[str, Any]] = []
    start = 0
    while start < len(text) and len(chunks) < MAX_CHUNKS:
        end = min(start + CHUNK_CHARS, len(text))
        if end < len(text):
            boundary = text.rfind("\n", start, end)
            if boundary > start + 500:
                end = boundary
        chunks.append({
            "text": text[start:end].strip(),
            "pageNumber": page_number,
            "chunkIndex": len(chunks),
        })
        if end >= len(text):
            break
        start = max(start + CHUNK_CHARS - CHUNK_OVERLAP, end - CHUNK_OVERLAP)
    return chunks


def cosine_similarity(left: list[float], right: list[float]) -> float:
    if not left or not right or len(left) != len(right):
        return 0.0
    left_norm = math.sqrt(sum(value * value for value in left))
    right_norm = math.sqrt(sum(value * value for value in right))
    if left_norm == 0 or right_norm == 0:
        return 0.0
    dot = sum(a * b for a, b in zip(left, right))
    return dot / (left_norm * right_norm)


class DocumentIntelligenceStore:
    def __init__(self, root: Path | None = None, ollama_base_url: str | None = None) -> None:
        self.root = root or document_root()
        self.files_dir = self.root / "files"
        self.index_dir = self.root / "index"
        self.registry_path = self.root / "documents.json"
        self.status_path = self.root / "status.json"
        self.ollama_base_url = (ollama_base_url or os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434")).rstrip("/")

    def _load_registry(self) -> dict[str, Any]:
        if not self.registry_path.exists():
            return {"version": 1, "documents": [], "cloudSharing": False, "updatedAt": _now()}
        try:
            document = json.loads(self.registry_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            return {"version": 1, "documents": [], "cloudSharing": False, "updatedAt": _now(), "_corrupted": True}
        if not isinstance(document, dict) or not isinstance(document.get("documents"), list):
            return {"version": 1, "documents": [], "cloudSharing": False, "updatedAt": _now(), "_corrupted": True}
        document["cloudSharing"] = document.get("cloudSharing") is True
        return document

    def _save_registry(self, registry: dict[str, Any]) -> None:
        registry.pop("_corrupted", None)
        registry["updatedAt"] = _now()
        registry["version"] = 1
        self.root.mkdir(parents=True, exist_ok=True)
        temporary = self.registry_path.with_suffix(".tmp")
        temporary.write_text(json.dumps(registry, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(temporary, self.registry_path)

    def status(self) -> dict[str, Any]:
        registry = self._load_registry()
        documents = registry["documents"]
        return {
            "cloudSharing": registry["cloudSharing"],
            "documentCount": len(documents),
            "embeddingModel": "nomic-embed-text:latest",
            "embeddingAvailable": self.embedding_available(),
            "ocrAvailable": False,
            "ocrNotice": "OCR is unavailable in this build. Scanned or image-only PDFs may contain no extracted text.",
            "corrupted": registry.get("_corrupted") is True,
        }

    def set_cloud_sharing(self, enabled: bool) -> dict[str, Any]:
        registry = self._load_registry()
        registry["cloudSharing"] = enabled is True
        self._save_registry(registry)
        return self.status()

    def embedding_available(self) -> bool:
        try:
            request = Request(f"{self.ollama_base_url}/api/embed", method="POST")
            data = json.dumps({"model": "nomic-embed-text:latest", "input": "CLIRO embedding check"}).encode("utf-8")
            request.data = data
            request.add_header("Content-Type", "application/json")
            with urlopen(request, timeout=3) as response:
                raw = response.read(500_000)
                payload = json.loads(raw)
                return isinstance(payload, dict) and bool(payload.get("embeddings"))
        except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError):
            return False

    def generate_embedding(self, text: str) -> tuple[list[float], str]:
        payload = json.dumps({
            "model": "nomic-embed-text:latest",
            "input": text,
        }).encode("utf-8")
        request = Request(
            f"{self.ollama_base_url}/api/embed",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=30) as response:
                result = json.loads(response.read(2_000_000))
            embeddings = result.get("embeddings") if isinstance(result, dict) else None
            if isinstance(embeddings, list) and embeddings and isinstance(embeddings[0], list):
                vector = [float(value) for value in embeddings[0]]
                if vector:
                    return vector, "nomic-embed-text:latest"
        except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError, TypeError, ValueError):
            pass
        return self._fallback_embedding(text), "cliro-local-hash-v1"

    @staticmethod
    def _fallback_embedding(text: str) -> list[float]:
        vector = [0.0] * 384
        for match in re.findall(r"[a-zA-Z0-9]+|[\u0B80-\u0BFF]+", text.lower()):
            digest = hashlib.sha256(match.encode("utf-8")).digest()
            for offset in range(0, 16, 2):
                index = int.from_bytes(digest[offset:offset + 2], "big") % len(vector)
                vector[index] += 1.0 if digest[offset] % 2 == 0 else -1.0
        return vector

    def validate_upload(self, filename: object, content: bytes) -> tuple[str, str]:
        if not isinstance(filename, str) or not filename.strip():
            raise DocumentError("A document filename is required.")
        filename = Path(filename).name
        suffix = Path(filename).suffix.lower()
        if suffix not in ALLOWED_SUFFIXES:
            raise DocumentError("Only PDF and TXT files are supported.", 415)
        if not content:
            raise DocumentError("The uploaded document is empty.")
        if len(content) > MAX_UPLOAD_BYTES:
            raise DocumentError("Document exceeds the 20 MB upload limit.", 413)
        if b"\x00" in content[:1024]:
            if suffix == ".txt":
                raise DocumentError("The TXT document appears to contain binary data.")
        return filename, suffix

    def upload(self, filename: object, content: bytes) -> dict[str, Any]:
        filename, suffix = self.validate_upload(filename, content)
        registry = self._load_registry()
        if registry.get("_corrupted"):
            raise DocumentError("Document registry is corrupted. It was not overwritten.", 409)
        document_id = str(uuid4())
        self.files_dir.mkdir(parents=True, exist_ok=True)
        stored_path = self.files_dir / f"{document_id}{suffix}"
        temporary = stored_path.with_suffix(stored_path.suffix + ".tmp")
        temporary.write_bytes(content)
        os.replace(temporary, stored_path)
        try:
            document = self._index_document(document_id, filename, suffix, stored_path)
            document["status"] = "indexed"
        except DocumentError as error:
            try:
                stored_path.unlink(missing_ok=True)
            except OSError:
                pass
            raise error
        except Exception as error:
            try:
                stored_path.unlink(missing_ok=True)
            except OSError:
                pass
            raise DocumentError(f"Document could not be indexed: {error}", 422)
        registry["documents"].append(document)
        self._save_registry(registry)
        return document

    def _extract_pages(self, suffix: str, stored_path: Path) -> list[dict[str, Any]]:
        if suffix == ".txt":
            try:
                text = stored_path.read_text(encoding="utf-8")
            except UnicodeDecodeError as error:
                raise DocumentError("The TXT file is not valid UTF-8.", 422) from error
            except OSError as error:
                raise DocumentError("The TXT file could not be read.", 422) from error
            text = clean_text(text)
            if not text:
                raise DocumentError("The TXT document contains no usable text.", 422)
            return [{"pageNumber": None, "text": text[:MAX_TEXT_CHARS]}]

        try:
            reader = PdfReader(str(stored_path))
            if reader.is_encrypted:
                raise DocumentError("Encrypted PDFs are not supported.", 422)
            pages: list[dict[str, Any]] = []
            for index, page in enumerate(reader.pages, start=1):
                try:
                    text = page.extract_text() or ""
                except Exception:
                    text = ""
                text = clean_text(text)
                if text:
                    pages.append({"pageNumber": index, "text": text[:MAX_TEXT_CHARS]})
            if not pages:
                raise DocumentError(
                    "No text could be extracted. The PDF may be scanned or image-only; OCR is unavailable.",
                    422,
                )
            return pages
        except DocumentError:
            raise
        except Exception as error:
            raise DocumentError("The PDF is invalid or corrupted.", 422) from error

    def _index_document(self, document_id: str, filename: str, suffix: str, stored_path: Path) -> dict[str, Any]:
        pages = self._extract_pages(suffix, stored_path)
        chunks: list[dict[str, Any]] = []
        for page in pages:
            chunks.extend(chunk_text(page["text"], page["pageNumber"]))
            if len(chunks) >= MAX_CHUNKS:
                chunks = chunks[:MAX_CHUNKS]
                break
        if not chunks:
            raise DocumentError("No text chunks could be created.", 422)

        indexed_chunks: list[dict[str, Any]] = []
        for chunk_index, chunk in enumerate(chunks):
            if not chunk["text"].strip():
                continue
            embedding, embedding_model = self.generate_embedding(chunk["text"])
            indexed_chunks.append({
                "documentId": document_id,
                "documentName": filename,
                "pageNumber": chunk["pageNumber"],
                "chunkIndex": chunk_index,
                "text": chunk["text"],
                "embedding": embedding,
                "embeddingModel": embedding_model,
            })

        self.index_dir.mkdir(parents=True, exist_ok=True)
        index_path = self.index_dir / f"{document_id}.json"
        temporary = index_path.with_suffix(".tmp")
        temporary.write_text(json.dumps({
            "documentId": document_id,
            "chunks": indexed_chunks,
        }, ensure_ascii=False), encoding="utf-8")
        os.replace(temporary, index_path)
        return {
            "id": document_id,
            "name": filename,
            "type": suffix.lstrip("."),
            "sizeBytes": stored_path.stat().st_size,
            "createdAt": _now(),
            "chunkCount": len(indexed_chunks),
            "pageCount": len(pages),
            "status": "indexing",
            "ocrAvailable": False,
            "ocrNotice": "OCR is unavailable. Scanned pages may not contain text." if suffix == ".pdf" else "",
        }

    def list_documents(self) -> list[dict[str, Any]]:
        registry = self._load_registry()
        return sorted(registry["documents"], key=lambda item: item["createdAt"], reverse=True)

    def delete_document(self, document_id: str) -> bool:
        registry = self._load_registry()
        document = next((item for item in registry["documents"] if item["id"] == document_id), None)
        if document is None:
            raise DocumentError("Document not found.", 404)
        suffix = "." + document["type"]
        for path in (
            self.files_dir / f"{document_id}{suffix}",
            self.index_dir / f"{document_id}.json",
        ):
            try:
                path.unlink(missing_ok=True)
            except OSError as error:
                raise DocumentError("Document files could not be deleted.", 500) from error
        registry["documents"] = [item for item in registry["documents"] if item["id"] != document_id]
        self._save_registry(registry)
        return True

    def retrieve(self, query: str, document_ids: Iterable[str] | None = None, top_k: int = TOP_K) -> list[dict[str, Any]]:
        query_embedding, _ = self.generate_embedding(query)
        allowed_ids = set(document_ids or [])
        registry = self._load_registry()
        known_ids = {document["id"] for document in registry["documents"]}
        if allowed_ids:
            known_ids &= allowed_ids
        matches: list[dict[str, Any]] = []
        for document_id in known_ids:
            index_path = self.index_dir / f"{document_id}.json"
            if not index_path.exists():
                continue
            try:
                index = json.loads(index_path.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError):
                continue
            if not isinstance(index, dict) or not isinstance(index.get("chunks"), list):
                continue
            for chunk in index["chunks"]:
                if not isinstance(chunk, dict) or not isinstance(chunk.get("embedding"), list):
                    continue
                similarity = cosine_similarity(query_embedding, chunk["embedding"])
                if similarity >= SIMILARITY_THRESHOLD:
                    matches.append({**chunk, "similarity": round(similarity, 6)})
        matches.sort(key=lambda item: item["similarity"], reverse=True)
        unique: list[dict[str, Any]] = []
        seen: set[str] = set()
        for match in matches:
            key = hashlib.sha256(match["text"].encode("utf-8")).hexdigest()
            if key in seen:
                continue
            seen.add(key)
            unique.append(match)
            if len(unique) >= max(1, min(top_k, 20)):
                break
        return unique
