"""CPU-only Evidence Semantic Vector Memory & Consolidation (inspired by OpenAmika's memory_f).
Zero VRAM footprint: uses deterministic hashed 384-dim n-gram embeddings + numpy cosine recall,
with optional external HTTP embedder support (AMIKA_EMBEDDING_URL).
"""
from __future__ import annotations

import datetime
import hashlib
import json
import os
import shutil
import threading
from pathlib import Path
from typing import Any, Optional

import numpy as np
import requests

from riko.config import ROOT

EMBED_DIM = 384
_lock = threading.RLock()
_bge_session = None
_bge_tokenizer = None
_bge_load_attempted = False

EVIDENCE_HEADER = (
    "[EVIDENCE MEMORY RULES] Below are recorded past statements and facts with timestamps. "
    "Later corrections always override earlier entries. "
    "If something is NOT in these records or recent chat, honestly say you don't remember — NEVER guess or fabricate."
)


def _models_dir() -> Path:
    d = ROOT / "memory_f" / "models" / "bge-small-en-v1.5"
    d.mkdir(parents=True, exist_ok=True)
    return d


def ensure_bge_small_model(download_if_missing: bool = True) -> bool:
    """Loads (and optionally downloads ~33 MB quantized) bge-small-en-v1.5 ONNX + tokenizer."""
    global _bge_session, _bge_tokenizer, _bge_load_attempted
    if _bge_session is not None and _bge_tokenizer is not None:
        return True
    if _bge_load_attempted and not download_if_missing:
        return False
    _bge_load_attempted = True
    try:
        import onnxruntime as ort
        from tokenizers import Tokenizer

        mdir = _models_dir()
        onnx_path = mdir / "model_quantized.onnx"
        tok_path = mdir / "tokenizer.json"

        if (not onnx_path.exists() or not tok_path.exists()) and download_if_missing:
            from huggingface_hub import hf_hub_download
            dl_tok = hf_hub_download(repo_id="Xenova/bge-small-en-v1.5", filename="tokenizer.json", local_dir=str(mdir))
            dl_onnx = hf_hub_download(repo_id="Xenova/bge-small-en-v1.5", filename="onnx/model_quantized.onnx", local_dir=str(mdir))
            if Path(dl_onnx).exists() and not onnx_path.exists():
                shutil.copy2(dl_onnx, onnx_path)
            if Path(dl_tok).exists() and not tok_path.exists():
                shutil.copy2(dl_tok, tok_path)

        if onnx_path.exists() and tok_path.exists():
            _bge_tokenizer = Tokenizer.from_file(str(tok_path))
            _bge_tokenizer.enable_truncation(max_length=256)
            _bge_session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
            return True
    except Exception:
        pass
    return False


def _embed_bge_small(text: str) -> Optional[np.ndarray]:
    if not ensure_bge_small_model(download_if_missing=False):
        return None
    try:
        enc = _bge_tokenizer.encode(text)
        input_ids = np.array([enc.ids], dtype=np.int64)
        attention_mask = np.array([enc.attention_mask], dtype=np.int64)
        token_type_ids = np.zeros_like(input_ids, dtype=np.int64)
        inputs = {"input_ids": input_ids, "attention_mask": attention_mask}
        if any(i.name == "token_type_ids" for i in _bge_session.get_inputs()):
            inputs["token_type_ids"] = token_type_ids
        outputs = _bge_session.run(None, inputs)
        # CLS pooling (standard for BGE models)
        vec = outputs[0][0, 0, :].astype(np.float32)
        norm = float(np.linalg.norm(vec))
        return (vec / norm) if norm > 0 else vec
    except Exception:
        return None


def _memory_dir() -> Path:
    d = ROOT / "memory_f"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _state_path() -> Path:
    return _memory_dir() / "state.json"


def _vectors_path() -> Path:
    return _memory_dir() / "state.vectors-384.f32"


def compute_embedding(text: str, embedding_url: Optional[str] = None) -> np.ndarray:
    """Computes a normalized 384-dim embedding using bge-small-en-v1.5 ONNX (if cached),
    external embedder URL, or deterministic CPU n-gram hashing fallback.
    """
    url = embedding_url or os.getenv("AMIKA_EMBEDDING_URL", "")
    if url:
        try:
            resp = requests.post(url, json={"text": text}, timeout=3)
            if resp.ok:
                vec = np.array(resp.json().get("embedding", []), dtype=np.float32)
                if vec.size > 0:
                    norm = np.linalg.norm(vec)
                    return vec / norm if norm > 0 else vec
        except Exception:
            pass

    neural_vec = _embed_bge_small(text)
    if neural_vec is not None:
        return neural_vec

    # Deterministic local CPU n-gram feature hashing fallback (0 VRAM)
    vec = np.zeros(EMBED_DIM, dtype=np.float32)
    clean = (text or "").lower().strip()
    if not clean:
        return vec
    tokens = clean.split()
    features = list(tokens)
    for tok in tokens:
        padded = f"<{tok}>"
        for i in range(max(0, len(padded) - 2)):
            features.append(padded[i : i + 3])
    for feat in features:
        h = int.from_bytes(hashlib.blake2b(feat.encode("utf-8"), digest_size=4).digest(), "little")
        idx = h % EMBED_DIM
        sign = 1.0 if ((h >> 16) & 1) == 0 else -1.0
        vec[idx] += sign
    norm = float(np.linalg.norm(vec))
    if norm > 0:
        vec /= norm
    return vec


def _load_state() -> dict[str, Any]:
    sp = _state_path()
    if not sp.exists():
        return {"records": [], "consolidations": []}
    try:
        data = json.loads(sp.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data.setdefault("records", [])
            data.setdefault("consolidations", [])
            return data
    except Exception:
        pass
    return {"records": [], "consolidations": []}


def _load_vectors(expected_count: int) -> np.ndarray:
    vp = _vectors_path()
    if not vp.exists() or expected_count == 0:
        return np.zeros((0, EMBED_DIM), dtype=np.float32)
    raw = np.fromfile(str(vp), dtype=np.float32)
    rows = raw.size // EMBED_DIM
    if rows == 0:
        return np.zeros((0, EMBED_DIM), dtype=np.float32)
    mat = raw[: rows * EMBED_DIM].reshape((rows, EMBED_DIM))
    return mat


def add_memory_record(
    text: str,
    source: str = "chat",
    tags: Optional[list[str]] = None,
    supersedes: Optional[str] = None,
) -> dict[str, Any]:
    """Adds an evidence record and appends its 384-dim float32 vector."""
    clean = (text or "").strip()
    if not clean:
        return {}
    rec = {
        "id": hashlib.sha1(f"{datetime.datetime.now().isoformat()}:{clean}".encode()).hexdigest()[:12],
        "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
        "text": clean,
        "source": source,
        "tags": [t.strip().lower() for t in (tags or []) if str(t).strip()],
        "supersedes": supersedes,
    }
    vec = compute_embedding(clean)
    with _lock:
        state = _load_state()
        mat = _load_vectors(len(state["records"]))
        state["records"].append(rec)
        new_mat = np.vstack([mat, vec.reshape(1, EMBED_DIM)]) if mat.shape[0] > 0 else vec.reshape(1, EMBED_DIM)
        with open(_state_path(), "w", encoding="utf-8") as f:
            f.write(json.dumps(state, indent=2, ensure_ascii=False))
        new_mat.astype(np.float32).tofile(str(_vectors_path()))
    return rec


def search_memories(query: str, top_k: int = 5, min_score: float = 0.12) -> list[dict[str, Any]]:
    """Performs numpy cosine similarity recall over stored evidence records."""
    with _lock:
        state = _load_state()
        records = state["records"]
        if not records:
            return []
        mat = _load_vectors(len(records))
        if mat.shape[0] == 0:
            return []
        q_vec = compute_embedding(query)
        n = min(len(records), mat.shape[0])
        scores = mat[:n] @ q_vec
        ranked_idx = np.argsort(-scores)[:top_k]
        results = []
        for idx in ranked_idx:
            score = float(scores[idx])
            if score >= min_score:
                item = dict(records[int(idx)])
                item["score"] = round(score, 4)
                results.append(item)
        return results


def consolidate_memories(level: str = "10min", max_items: int = 12) -> dict[str, Any]:
    """Consolidates recent un-summarized records into a compact checkpoint summary."""
    with _lock:
        state = _load_state()
        records = state["records"]
        if not records:
            return {"level": level, "count": 0, "summary": ""}
        recent = records[-max_items:]
        bullets = "; ".join(f"[{r['timestamp']}] {r['text']}" for r in recent)
        entry = {
            "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
            "level": level,
            "count": len(recent),
            "summary": bullets[:1500],
        }
        state["consolidations"].append(entry)
        if len(state["consolidations"]) > 50:
            state["consolidations"] = state["consolidations"][-50:]
        _state_path().write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
        return entry


def get_evidence_context(query: str, top_k: int = 4) -> str:
    """Builds an evidence-grounded memory block for prompt injection."""
    hits = search_memories(query, top_k=top_k)
    if not hits:
        return ""
    lines = [EVIDENCE_HEADER]
    for h in hits:
        lines.append(f"- ({h['timestamp']}, score={h['score']}): {h['text']}")
    return "\n" + "\n".join(lines) + "\n"


def wipe_memory_with_backup() -> str:
    """Backs up memory_f/, episodes.json, and chat_history.json into memory_backups/ before wiping."""
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_dir = ROOT / "memory_backups" / ts
    backup_dir.mkdir(parents=True, exist_ok=True)
    with _lock:
        for fname in ["episodes.json", "chat_history.json", "MEMORIES.md"]:
            src = ROOT / fname
            if src.exists():
                shutil.copy2(src, backup_dir / fname)
        md = _memory_dir()
        if md.exists():
            shutil.copytree(md, backup_dir / "memory_f", dirs_exist_ok=True)
            for child in md.iterdir():
                if child.is_file():
                    child.unlink()
        if (ROOT / "episodes.json").exists():
            (ROOT / "episodes.json").write_text("[]", encoding="utf-8")
        if (ROOT / "chat_history.json").exists():
            (ROOT / "chat_history.json").write_text("[]", encoding="utf-8")
    return str(backup_dir)
