"""Gestion persistante des documents réellement indexés.

ChromaDB est la source de vérité du catalogue. Le registre apporte les métadonnées,
jamais une preuve d'indexation. Les copies sont regroupées sur une empreinte de
contenu vérifiée, pas sur une ressemblance de nom. Les écritures sont sérialisées
et compensées en cas d'échec (vecteurs, JSON et fichiers concernés).
"""

from __future__ import annotations

import json
import logging
import re
import shutil
import tempfile
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Iterator

from filelock import FileLock, Timeout

from src.categories import CATEGORY_LABELS, normalize_category
from src.document_files import (
    ALLOWED_EXTENSIONS, DocumentFileError, MAX_UPLOAD_BYTES, MIME_TYPES, content_hash,
    extract_text, safe_filename, text_hash,
)

logger = logging.getLogger(__name__)
_UPLOAD_PREFIX = re.compile(r"^[0-9a-fA-F]{8}_")


class DocumentError(RuntimeError):
    def __init__(self, message: str, status: int = 503):
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class DocumentPaths:
    root: Path

    @property
    def data(self) -> Path:
        return self.root / "data"

    @property
    def registry(self) -> Path:
        return self.data / "documents_registry.json"

    @property
    def chunks(self) -> Path:
        return self.data / "chunks" / "all_chunks.json"

    @property
    def uploads(self) -> Path:
        return self.data / "uploads"


def _atomic_write(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        temporary.write_bytes(content)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def _json_bytes(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _source_order(source: str) -> tuple[bool, str]:
    return bool(_UPLOAD_PREFIX.match(source)), source.casefold()


def _index(row: dict) -> int:
    try:
        return int(row["metadata"].get("chunk_index", 0))
    except (TypeError, ValueError):
        return 0


@lru_cache(maxsize=256)
def _file_fingerprints(filename: str, modified_ns: int, size: int) -> tuple[str, str | None]:
    # Les paramètres stat invalident le cache dès que le fichier est remplacé.
    content = Path(filename).read_bytes()
    try:
        text, _ = extract_text(filename, content)
        normalized = text_hash(text) if text.strip() else None
    except DocumentFileError:
        normalized = None
    return content_hash(content), normalized


@dataclass
class IndexedDocument:
    info: dict[str, Any]
    sources: list[str]
    rows: list[dict[str, Any]]
    entry: dict[str, Any]
    original: Path | None

    @property
    def id(self) -> str:
        return self.info["document_id"]

    @property
    def filename(self) -> str:
        return self.info["filename"]


class DocumentStore:
    def __init__(self, paths: DocumentPaths, collection_provider: Callable[[], Any],
                 collection_initializer: Callable[[], Any] | None = None):
        self.paths = paths
        self.collection_provider = collection_provider
        self.collection_initializer = collection_initializer
        self.paths.data.mkdir(parents=True, exist_ok=True)
        self._lock = FileLock(str(self.paths.data / ".documents.lock"), timeout=15)

    @contextmanager
    def locked(self) -> Iterator[None]:
        try:
            with self._lock:
                yield
        except Timeout as exc:
            raise DocumentError("Une autre opération documentaire est en cours. Réessayez dans un instant.") from exc

    def _read_json(self, path: Path, expected: type, empty: Any) -> Any:
        if not path.exists():
            return empty
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(value, expected):
                raise ValueError("Format invalide")
            if path == self.paths.registry and any(not isinstance(v, dict) for v in value.values()):
                raise ValueError("Entrée invalide")
            if expected is list and any(not isinstance(v, dict) for v in value):
                raise ValueError("Entrée invalide")
            return value
        except (OSError, ValueError) as exc:
            raise DocumentError("Les données documentaires sont illisibles. Aucune modification n'a été effectuée.") from exc

    def _registry(self) -> dict[str, dict[str, Any]]:
        return self._read_json(self.paths.registry, dict, {})

    def _collection(self) -> Any:
        try:
            return self.collection_provider()
        except Exception as exc:
            raise DocumentError(
                "L'index documentaire est indisponible. Vérifiez ChromaDB et créez l'index "
                "s'il n'existe pas encore. Aucun catalogue simulé n'est affiché."
            ) from exc

    def _safe_path(self, directory: Path, name: str) -> Path | None:
        try:
            safe_filename(name)
            path = directory / name
            if not directory.resolve().is_relative_to(self.paths.data.resolve()):
                return None
            # Ne jamais suivre un lien symbolique en dehors des répertoires gérés.
            if path.is_symlink() or path.resolve().parent != directory.resolve():
                return None
            return path if path.is_file() else None
        except (DocumentFileError, OSError, ValueError):
            return None

    def _files(self, source: str, entry: dict) -> list[Path]:
        try:
            safe_filename(source)
        except DocumentFileError:
            return []
        candidates = [(self.paths.uploads, source), (self.paths.data / "processed", source)]
        if not _UPLOAD_PREFIX.match(source):
            original_type = str(entry.get("type_original", "")).lower()
            original_name = (str(Path(source).with_suffix("." + original_type))
                             if original_type in {"pdf", "docx", "txt", "html", "htm"} else source)
            # Le TXT traité n'est pas un deuxième original : un homonyme dans
            # raw/ peut appartenir à un autre fichier et ne doit pas être retiré.
            candidates.append((self.paths.data / "raw", original_name))
        files = [path for directory, name in candidates if (path := self._safe_path(directory, name))]
        if _UPLOAD_PREFIX.match(source):
            sidecar = self._safe_path(self.paths.uploads, source[:8] + ".analysis.json")
            if sidecar:
                files.append(sidecar)
        return list(dict.fromkeys(files))

    def _original(self, source: str, entry: dict) -> Path | None:
        files = self._files(source, entry)
        return next((path for path in files if path.parent in {
            self.paths.uploads, self.paths.data / "raw",
        } and not path.name.endswith(".analysis.json")), None)

    def _catalogue(self, collection: Any, registry: dict) -> list[IndexedDocument]:
        try:
            data = collection.get(include=["documents", "metadatas"])
        except Exception as exc:
            raise DocumentError("Impossible de lire les documents de l'index. Réessayez après vérification de ChromaDB.") from exc
        by_source: dict[str, list[dict]] = {}
        for ident, text, metadata in zip(data["ids"], data.get("documents") or [], data.get("metadatas") or []):
            source = (metadata or {}).get("source")
            if not isinstance(source, str) or not source.strip() or not text or not text.strip():
                continue
            by_source.setdefault(source, []).append({"id": ident, "document": text, "metadata": metadata})
        for rows in by_source.values():
            rows.sort(key=lambda row: (_index(row), row["id"]))

        parents = {source: source for source in by_source}

        def root(source: str) -> str:
            while parents[source] != source:
                parents[source] = parents[parents[source]]
                source = parents[source]
            return source

        seen: dict[tuple[str, str], str] = {}
        fingerprints: dict[str, tuple[str | None, str | None]] = {}
        originals: dict[str, Path | None] = {}
        for source, rows in by_source.items():
            entry = registry.get(source, {})
            first = rows[0]["metadata"]
            original = self._original(source, {**first, **entry})
            originals[source] = original
            binary = entry.get("sha256") or first.get("content_sha256")
            normalized = entry.get("text_sha256") or first.get("text_sha256")
            if original:
                try:
                    stat = original.stat()
                    binary, normalized = _file_fingerprints(str(original), stat.st_mtime_ns, stat.st_size)
                except OSError:
                    pass
            binary = binary if isinstance(binary, str) and re.fullmatch(r"[0-9a-f]{64}", binary) else None
            normalized = normalized if isinstance(normalized, str) and re.fullmatch(r"[0-9a-f]{64}", normalized) else None
            fingerprints[source] = binary, normalized
            keys = [("chunks", text_hash("\n".join(row["document"] for row in rows)))]
            if binary:
                keys.append(("binary", binary))
            if normalized:
                keys.append(("text", normalized))
            ident = entry.get("document_id") or first.get("document_id")
            if isinstance(ident, str) and re.fullmatch(r"[0-9a-f]{32}", ident):
                keys.append(("id", ident))
            for key in keys:
                if key in seen:
                    parents[root(source)] = root(seen[key])
                seen[key] = source

        groups: dict[str, list[str]] = {}
        for source in by_source:
            groups.setdefault(root(source), []).append(source)
        documents = []
        for sources in groups.values():
            sources.sort(key=_source_order)
            primary = sources[0]
            # Un choix enregistré reste stable lors des lectures suivantes.
            for source in sources:
                preferred = registry.get(source, {}).get("primary_source")
                if preferred in sources:
                    primary = preferred
                    break
            rows = by_source[primary]
            first = rows[0]["metadata"]
            entry = {**first, **registry.get(primary, {})}
            explicit_id = next((registry.get(s, {}).get("document_id") or by_source[s][0]["metadata"].get("document_id")
                                for s in sources if registry.get(s, {}).get("document_id") or by_source[s][0]["metadata"].get("document_id")), None)
            ident = explicit_id if isinstance(explicit_id, str) and re.fullmatch(r"[0-9a-f]{32}", explicit_id) else content_hash(primary.encode())[:32]
            original = originals[primary] or next((originals[s] for s in sources if originals[s]), None)
            original_name = _UPLOAD_PREFIX.sub("", original.name if original else primary)
            info = {
                "document_id": ident,
                "filename": primary,
                "display_name": str(entry.get("display_name") or original_name),
                "categorie": normalize_category(first.get("categorie") or entry.get("categorie", "Inconnu")),
                "date_ajout": str(entry.get("date_ajout", "inconnue")),
                "date_modification": str(entry.get("date_modification", "")),
                "type_original": str(entry.get("type_original") or Path(original_name).suffix.lstrip(".").upper()),
                "chunks_count": len(rows),
                "copies_count": len(sources),
                "original_available": original is not None,
                "original_name": original_name,
            }
            revision_data = {
                "sources": [(s, by_source[s], registry.get(s), fingerprints[s]) for s in sources],
                "info": info,
            }
            info["revision"] = content_hash(json.dumps(revision_data, sort_keys=True, ensure_ascii=False).encode())
            documents.append(IndexedDocument(info, sources, rows, entry, original))
        return sorted(documents, key=lambda doc: (doc.info["display_name"].casefold(), doc.id))

    @contextmanager
    def index_view(self) -> Iterator[tuple[Any, list[IndexedDocument], dict]]:
        with self.locked():
            collection = self._collection()
            registry = self._registry()
            yield collection, self._catalogue(collection, registry), registry

    @staticmethod
    def _find(documents: list[IndexedDocument], ident: str) -> IndexedDocument:
        document = next((doc for doc in documents if doc.id == ident or ident in doc.sources), None)
        if document is None:
            raise DocumentError("Ce document n'est plus présent dans l'index. Actualisez la liste.", 404)
        return document

    @staticmethod
    def _check_revision(document: IndexedDocument, revision: str) -> None:
        if document.info["revision"] != revision:
            raise DocumentError("Ce document a changé depuis son ouverture. Actualisez-le avant de réessayer.", 409)

    def list_documents(self, category: str | None = None) -> list[dict]:
        with self.index_view() as (_, documents, _):
            return [doc.info for doc in documents if not category or doc.info["categorie"] == category]

    def detail(self, ident: str, offset: int = 0, limit: int = 5) -> dict:
        with self.index_view() as (_, documents, _):
            doc = self._find(documents, ident)
            return {
                **doc.info, "sources": doc.sources,
                "validation_manuelle": bool(doc.entry.get("validation_manuelle")),
                "classification_initiale": doc.entry.get("classification_initiale"),
                "offset": offset,
                "passages": [{"chunk_index": _index(row), "section": str(row["metadata"].get("section", "")),
                              "page": row["metadata"].get("page"), "page_end": row["metadata"].get("page_end"),
                              "texte": row["document"]} for row in doc.rows[offset:offset + limit]],
            }

    def download(self, ident: str, original: bool = True) -> tuple[bytes, str, str]:
        with self.index_view() as (_, documents, _):
            doc = self._find(documents, ident)
            if original:
                if not doc.original:
                    raise DocumentError("Le fichier original n'est plus disponible. Le texte indexé reste consultable et téléchargeable.", 404)
                try:
                    content = doc.original.read_bytes()
                except OSError as exc:
                    raise DocumentError("Impossible de lire le fichier original.") from exc
                suffix = doc.original.suffix.lower()
            else:
                content = "\n\n".join(f"Passage {index + 1}\n{row['document']}" for index, row in enumerate(doc.rows)).encode("utf-8")
                suffix = ".txt"
            name = doc.info["display_name"]
            try:
                safe_filename(name)
            except DocumentFileError:
                name = "document"
            if Path(name).suffix.lower() != suffix:
                name += suffix
            return content, name, MIME_TYPES.get(suffix, "application/octet-stream")

    def save_upload(self, filename: str, content: bytes, analysis: dict) -> str:
        try:
            safe_filename(filename)
        except DocumentFileError as exc:
            raise DocumentError(str(exc), 400) from exc
        if Path(filename).suffix.lower() not in ALLOWED_EXTENSIONS:
            raise DocumentError("Formats acceptés : PDF, TXT et DOCX.", 400)
        if not content or len(content) > MAX_UPLOAD_BYTES:
            raise DocumentError("Fichier vide ou supérieur à 20 Mo.", 413 if content else 400)
        with self.locked():
            self.paths.uploads.mkdir(parents=True, exist_ok=True)
            while True:
                ident = uuid.uuid4().hex[:8]
                if not list(self.paths.uploads.glob(f"{ident}*")):
                    break
            path = self.paths.uploads / f"{ident}_{filename}"
            _atomic_write(path, content)
            try:
                _atomic_write(self.paths.uploads / f"{ident}.analysis.json", _json_bytes(analysis))
            except Exception:
                path.unlink(missing_ok=True)
                raise
            return ident

    def _staged(self, file_id: str) -> tuple[str, str, int, dict]:
        if not re.fullmatch(r"[0-9a-f]{8}", file_id):
            raise DocumentError("Identifiant d'upload invalide.", 400)
        matches = list(self.paths.uploads.glob(f"{file_id}_*"))
        if len(matches) != 1 or self._safe_path(self.paths.uploads, matches[0].name) is None:
            raise DocumentError("Upload introuvable. Déposez de nouveau le fichier.", 404)
        path = matches[0]
        if path.stat().st_size > MAX_UPLOAD_BYTES:
            raise DocumentError("Le fichier dépasse la limite de 20 Mo.", 413)
        content = path.read_bytes()
        try:
            text, pages = extract_text(path.name, content)
        except DocumentFileError as exc:
            raise DocumentError(str(exc), 422) from exc
        if len(text.strip()) < 50:
            raise DocumentError("Texte insuffisant : 50 caractères minimum.", 422)
        sidecar = self.paths.uploads / f"{file_id}.analysis.json"
        analysis = self._read_json(sidecar, dict, {}) if sidecar.exists() else {}
        return path.name, text, pages, {**analysis, "sha256": content_hash(content), "text_sha256": text_hash(text)}

    @staticmethod
    def _category(category: str) -> str:
        category = normalize_category(category)
        if category not in CATEGORY_LABELS:
            raise DocumentError("Choisissez une des cinq catégories documentaires.", 400)
        return category

    @staticmethod
    def _name(name: str) -> str:
        name = name.strip()
        try:
            safe_filename(name)
        except DocumentFileError as exc:
            raise DocumentError("Le nom doit être non vide, sans chemin ni caractère de contrôle.", 400) from exc
        if len(name) > 160:
            raise DocumentError("Le nom d'affichage est limité à 160 caractères.", 400)
        return name

    def _linked_sources(self, doc: IndexedDocument, registry: dict) -> set[str]:
        return set(doc.sources) | {source for source, info in registry.items() if info.get("document_id") == doc.id}

    def _owned_files(self, sources: set[str], registry: dict, documents: list[IndexedDocument]) -> list[Path]:
        entries = dict(registry)
        for doc in documents:
            for source in doc.sources:
                entries[source] = {**doc.entry, **entries.get(source, {})}
        shared = {path for source, entry in entries.items() if source not in sources
                  for path in self._files(source, entry)}
        # Une référence historique peut partager un original avec une autre
        # fiche : retirer ses vecteurs, jamais le fichier de l'autre document.
        return list(dict.fromkeys(path for source in sources
                                  for path in self._files(source, entries.get(source, {})) if path not in shared))

    @staticmethod
    def _snapshot(collection: Any, sources: set[str]) -> list[dict]:
        if not sources:
            return []
        data = collection.get(where={"source": {"$in": sorted(sources)}}, include=["documents", "metadatas", "embeddings"])
        embeddings = data.get("embeddings")
        return [{"id": ident, "document": data["documents"][index], "metadata": data["metadatas"][index],
                 "embedding": embeddings[index].tolist() if hasattr(embeddings[index], "tolist") else embeddings[index]}
                for index, ident in enumerate(data["ids"])]

    @staticmethod
    def _upsert(collection: Any, rows: list[dict]) -> None:
        for start in range(0, len(rows), 64):
            batch = rows[start:start + 64]
            collection.upsert(ids=[row["id"] for row in batch],
                              documents=[row["document"] for row in batch],
                              metadatas=[row["metadata"] for row in batch],
                              embeddings=[row["embedding"] for row in batch])

    def _apply(self, collection: Any, previous: list[dict], current: list[dict], registry: dict,
               chunks: list[dict], remove_files: list[Path] | None = None) -> None:
        """Compensation des changements si une étape échoue ; jamais de ré-embedding au rollback."""
        paths = [self.paths.registry, self.paths.chunks]
        saved = {path: path.read_bytes() if path.exists() else None for path in paths}
        before_ids, after_ids = {row["id"] for row in previous}, {row["id"] for row in current}
        moved: list[tuple[Path, Path]] = []
        trash = Path(tempfile.mkdtemp(prefix=".document-transaction-", dir=self.paths.data))
        try:
            for index, path in enumerate(remove_files or []):
                destination = trash / str(index)
                path.replace(destination)
                moved.append((path, destination))
            self._upsert(collection, current)
            stale = before_ids - after_ids
            if stale:
                collection.delete(ids=sorted(stale))
            _atomic_write(self.paths.registry, _json_bytes(registry))
            if saved[self.paths.chunks] is not None or chunks:
                _atomic_write(self.paths.chunks, _json_bytes(chunks))
        except Exception as exc:
            logger.exception("Échec de mutation documentaire ; restauration")
            try:
                # Chroma fusionne les métadonnées lors d'un upsert. Supprimer
                # aussi les IDs préexistants retire les champs ajoutés par la
                # tentative échouée et restaure exactement l'ancien instantané.
                affected_ids = after_ids | before_ids
                if affected_ids:
                    collection.delete(ids=sorted(affected_ids))
                self._upsert(collection, previous)
                for path, content in saved.items():
                    if content is None:
                        path.unlink(missing_ok=True)
                    else:
                        _atomic_write(path, content)
                for path, destination in reversed(moved):
                    destination.replace(path)
            except Exception as rollback_error:
                logger.critical("Restauration incomplète, fichiers de secours : %s", trash, exc_info=True)
                raise DocumentError("Opération interrompue et restauration incomplète. Ne relancez pas d'écriture ; consultez logs/app.log.", 500) from rollback_error
            shutil.rmtree(trash, ignore_errors=True)
            raise DocumentError("L'opération a échoué et a été annulée. Le document précédent est conservé.") from exc
        # Ne pas supprimer les fichiers de secours si la restauration elle-même a échoué.
        shutil.rmtree(trash, ignore_errors=True)

    def update(self, ident: str, display_name: str, category: str, revision: str) -> dict:
        category, display_name = self._category(category), self._name(display_name)
        with self.index_view() as (collection, documents, registry):
            doc = self._find(documents, ident)
            self._check_revision(doc, revision)
            self._update_metadata(collection, registry, doc, display_name, category)
        return self.detail(doc.id)

    def _update_metadata(self, collection: Any, registry: dict, doc: IndexedDocument,
                         display_name: str, category: str, incoming: tuple[str, int, dict] | None = None) -> None:
        sources = self._linked_sources(doc, registry)
        previous = self._snapshot(collection, set(doc.sources))
        modified = _now()
        fields = {"categorie": category, "display_name": display_name, "document_id": doc.id,
                  "primary_source": doc.filename, "date_modification": modified, "validation_manuelle": True}
        current = [{**row, "metadata": {**row["metadata"], **fields}} for row in previous]
        for source in sources:
            defaults = {"date_ajout": doc.info["date_ajout"], "type_original": doc.info["type_original"]}
            registry[source] = {**defaults, **registry.get(source, {}), **fields}
        if incoming:
            source, pages, analysis = incoming
            if source not in sources:
                registry[source] = {**fields, "date_ajout": modified[:10], "type_original": Path(source).suffix[1:].upper(),
                                    "chunks_count": 0, "status": "copie regroupée", "duplicate_of": doc.filename}
            registry[source].update({"classification_initiale": analysis,
                                     "sha256": analysis["sha256"], "text_sha256": analysis["text_sha256"]})
            if pages:
                registry[source]["pages"] = pages
            # Conserver le dernier choix humain et son analyse sur la fiche canonique.
            registry[doc.filename]["classification_initiale"] = analysis
        chunks = self._read_json(self.paths.chunks, list, [])
        self._apply(collection, previous, current, registry, chunks)

    def delete(self, ident: str, revision: str) -> dict:
        with self.index_view() as (collection, documents, registry):
            doc = self._find(documents, ident)
            self._check_revision(doc, revision)
            sources = self._linked_sources(doc, registry)
            files = self._owned_files(sources, registry, documents)
            previous = self._snapshot(collection, set(doc.sources))
            chunks = [chunk for chunk in self._read_json(self.paths.chunks, list, []) if chunk.get("source") not in sources]
            remaining = {source: entry for source, entry in registry.items() if source not in sources}
            self._apply(collection, previous, [], remaining, chunks, files)
            return {"status": "success", "document_id": doc.id, "message": "Document supprimé de l'index, du registre et des fichiers gérés.",
                    "nb_chunks_supprimes": len(previous), "nb_copies_supprimees": len(doc.sources)}

    @staticmethod
    def _duplicate(documents: list[IndexedDocument], source: str, analysis: dict) -> IndexedDocument | None:
        for doc in documents:
            if source in doc.sources:
                return doc
            for row in doc.rows:
                meta = row["metadata"]
                if meta.get("content_sha256") == analysis["sha256"] or meta.get("text_sha256") == analysis["text_sha256"]:
                    return doc
            if doc.original:
                try:
                    stat = doc.original.stat()
                    binary, normalized = _file_fingerprints(str(doc.original), stat.st_mtime_ns, stat.st_size)
                    if binary == analysis["sha256"] or normalized == analysis["text_sha256"]:
                        return doc
                except OSError:
                    pass
            if doc.entry.get("sha256") == analysis["sha256"] or doc.entry.get("text_sha256") == analysis["text_sha256"]:
                return doc
        return None

    def _new_rows(self, source: str, prepared: list[dict], category: str, ident: str,
                  display_name: str, analysis: dict, added_on: str) -> list[dict]:
        prefix = content_hash(source.encode())[:20]
        rows = []
        for index, row in enumerate(prepared):
            metadata = {"source": source, "categorie": category, "document_id": ident, "display_name": display_name,
                        "date_ajout": added_on, "date_modification": _now(), "chunk_index": index,
                        "char_count": len(row["document"]), "section": row["section"] or "Sans section",
                        "type_original": Path(source).suffix[1:].upper(),
                        "content_sha256": analysis["sha256"], "text_sha256": analysis["text_sha256"]}
            if row.get("page") is not None:
                metadata["page"] = int(row["page"])
                metadata["page_end"] = int(row.get("page_end") or row["page"])
            rows.append({"id": f"upload_{prefix}_chunk_{index}", "document": row["document"],
                         "embedding": row["embedding"], "metadata": metadata})
        return rows

    @staticmethod
    def _prepare(text: str) -> list[dict]:
        try:
            from src.ingestion.ingest_upload import prepare_document
            return prepare_document(text)
        except Exception as exc:
            logger.warning("Préparation documentaire impossible : %s", exc)
            raise DocumentError("L'indexation est indisponible. Vérifiez le modèle d'embedding et ChromaDB, puis réessayez.") from exc

    @staticmethod
    def _confirmation(doc: IndexedDocument, file_id: str, duplicate: bool = False) -> dict:
        return {"status": "success", "file_id": file_id, "document_id": doc.id, "source_file": doc.filename,
                "categorie": doc.info["categorie"], "display_name": doc.info["display_name"], "indexe": True, "nb_chunks": doc.info["chunks_count"],
                "validation_manuelle": True, "duplicate": duplicate,
                "message": ("Ce contenu est déjà indexé : votre catégorie est appliquée au document existant, sans doublon."
                            if duplicate else "Document validé et indexé. Il est utilisable dans la recherche et les questions.")}

    def confirm_upload(self, file_id: str, category: str) -> dict:
        category = self._category(category)
        with self.locked():
            source, text, pages, analysis = self._staged(file_id)
        try:
            if self.collection_initializer:
                with self.locked():
                    try:
                        self.collection_initializer()
                    except Exception as exc:
                        raise DocumentError("Impossible d'ouvrir ou d'initialiser l'index documentaire.") from exc
            with self.index_view() as (collection, documents, registry):
                existing = self._duplicate(documents, source, analysis)
                if existing:
                    self._update_metadata(collection, registry, existing, existing.info["display_name"], category, (source, pages, analysis))
                    updated = self._find(self._catalogue(collection, registry), existing.id)
                    return self._confirmation(updated, file_id, source not in existing.sources)
            # Le calcul lourd est hors verrou : consultation et autres opérations restent accessibles.
            prepared = self._prepare(text)
            with self.index_view() as (collection, documents, registry):
                # Une confirmation concurrente a pu indexer ou supprimer le dépôt.
                _, _, _, current_analysis = self._staged(file_id)
                if current_analysis["sha256"] != analysis["sha256"]:
                    raise DocumentError("Le fichier déposé a changé. Déposez-le de nouveau.", 409)
                existing = self._duplicate(documents, source, analysis)
                if existing:
                    self._update_metadata(collection, registry, existing, existing.info["display_name"], category, (source, pages, analysis))
                    return self._confirmation(self._find(self._catalogue(collection, registry), existing.id), file_id, source not in existing.sources)
                ident = content_hash(source.encode())[:32]
                name = _UPLOAD_PREFIX.sub("", source)[:160]
                added_on = _now()[:10]
                rows = self._new_rows(source, prepared, category, ident, name, analysis, added_on)
                registry[source] = {"document_id": ident, "display_name": name, "primary_source": source,
                                    "categorie": category, "date_ajout": added_on, "type_original": Path(source).suffix[1:].upper(),
                                    "chunks_count": len(rows), "status": "indexé", "validation_manuelle": True,
                                    "classification_initiale": analysis, "sha256": analysis["sha256"], "text_sha256": analysis["text_sha256"]}
                if pages:
                    registry[source]["pages"] = pages
                self._apply(collection, [], rows, registry, self._read_json(self.paths.chunks, list, []))
                return self._confirmation(self._find(self._catalogue(collection, registry), ident), file_id)
        except DocumentError as exc:
            if exc.status != 503:
                raise
            with self.locked():
                registry = self._registry()
                # Ne pas déclasser un document déjà indexé lors d'une panne de reconnexion.
                if source not in registry or not registry[source].get("chunks_count"):
                    registry[source] = {**registry.get(source, {}), "categorie": category, "date_ajout": _now()[:10],
                                        "type_original": Path(source).suffix[1:].upper(), "status": "confirmé, indexation à effectuer",
                                        "chunks_count": 0, "validation_manuelle": True, "classification_initiale": analysis}
                    _atomic_write(self.paths.registry, _json_bytes(registry))
            return {"status": "success", "file_id": file_id, "source_file": source, "categorie": category,
                    "indexe": False, "nb_chunks": 0, "validation_manuelle": True, "duplicate": False,
                    "message": "Document confirmé, mais pas encore indexé. Il ne sera utilisable qu'après une indexation réussie. " + str(exc)}

    def index_text(self, source: str, text: str, category: str, *, pages: int | None = None) -> int:
        """Compatibilité des appels Python d'ingestion, avec transaction et dédoublonnage."""
        try:
            safe_filename(source)
        except DocumentFileError as exc:
            raise DocumentError(str(exc), 400) from exc
        category = self._category(category)
        analysis = {"sha256": content_hash(text.encode()), "text_sha256": text_hash(text)}
        prepared = self._prepare(text)
        with self.index_view() as (collection, documents, registry):
            existing = self._duplicate(documents, source, analysis)
            if existing:
                self._update_metadata(collection, registry, existing, existing.info["display_name"], category)
                return existing.info["chunks_count"]
            ident, added_on = content_hash(source.encode())[:32], _now()[:10]
            name = _UPLOAD_PREFIX.sub("", source)[:160]
            rows = self._new_rows(source, prepared, category, ident, name, analysis, added_on)
            registry[source] = {"document_id": ident, "display_name": name, "primary_source": source,
                                "categorie": category, "date_ajout": added_on, "type_original": Path(source).suffix[1:].upper(),
                                "chunks_count": len(rows), "status": "indexé", "validation_manuelle": True,
                                "sha256": analysis["sha256"], "text_sha256": analysis["text_sha256"]}
            if pages and pages > 0:
                registry[source]["pages"] = pages
            self._apply(collection, [], rows, registry, self._read_json(self.paths.chunks, list, []))
            return len(rows)

    def replace(self, ident: str, file_id: str, category: str, revision: str) -> dict:
        category = self._category(category)
        with self.locked():
            source, text, pages, analysis = self._staged(file_id)
        reusable = None
        with self.index_view() as (collection, documents, _):
            old = self._find(documents, ident)
            self._check_revision(old, revision)
            duplicate = self._duplicate(documents, source, analysis)
            if duplicate and duplicate.id != old.id:
                raise DocumentError("Ce contenu appartient déjà à un autre document. Aucun remplacement n'a été effectué.", 409)
            if duplicate:
                # Même texte : conserver les embeddings, mais remplacer aussi
                # l'original et la source. Un nouveau PDF de même contenu doit
                # être réellement téléchargeable, pas ignoré comme un réimport.
                reusable = self._snapshot(collection, {old.filename})
        prepared = ([{"document": row["document"], "embedding": row["embedding"],
                      "section": row["metadata"].get("section", ""),
                      "page": row["metadata"].get("page"),
                      "page_end": row["metadata"].get("page_end")}
                     for row in sorted(reusable, key=_index)] if reusable is not None
                    else self._prepare(text))  # Tout échec conserve l'ancienne version.
        with self.index_view() as (collection, documents, registry):
            doc = self._find(documents, ident)
            self._check_revision(doc, revision)
            _, _, _, current_analysis = self._staged(file_id)
            if current_analysis["sha256"] != analysis["sha256"]:
                raise DocumentError("Le fichier déposé a changé. Déposez-le de nouveau.", 409)
            duplicate = self._duplicate(documents, source, analysis)
            if duplicate and duplicate.id != doc.id:
                raise DocumentError("Ce contenu vient d'être indexé ailleurs. Actualisez la liste.", 409)
            sources = self._linked_sources(doc, registry)
            previous = self._snapshot(collection, set(doc.sources))
            name = (_UPLOAD_PREFIX.sub("", source)[:160] if doc.info["display_name"] == doc.info["original_name"]
                    else doc.info["display_name"])
            rows = self._new_rows(source, prepared, category, doc.id, name, analysis, doc.info["date_ajout"])
            files = [path for path in self._owned_files(sources, registry, documents)
                     if path.name not in {source, file_id + ".analysis.json"}]
            remaining = {key: entry for key, entry in registry.items() if key not in sources}
            remaining[source] = {"document_id": doc.id, "primary_source": source, "display_name": name,
                                 "categorie": category, "date_ajout": doc.info["date_ajout"], "date_modification": _now(),
                                 "type_original": Path(source).suffix[1:].upper(), "chunks_count": len(rows), "status": "indexé",
                                 "validation_manuelle": True, "classification_initiale": analysis,
                                 "sha256": analysis["sha256"], "text_sha256": analysis["text_sha256"]}
            if pages:
                remaining[source]["pages"] = pages
            chunks = [chunk for chunk in self._read_json(self.paths.chunks, list, []) if chunk.get("source") not in sources]
            self._apply(collection, previous, rows, remaining, chunks, files)
            result = self._confirmation(self._find(self._catalogue(collection, remaining), doc.id), file_id)
            result["message"] = "Document remplacé et réindexé. Seule la nouvelle version est utilisée."
            return result

@lru_cache(maxsize=1)
def get_document_store() -> DocumentStore:
    from src.rag.retriever import get_retriever
    return DocumentStore(DocumentPaths(Path(__file__).resolve().parents[1]),
                         lambda: get_retriever().get_collection(),
                         lambda: get_retriever().get_collection(create=True))
