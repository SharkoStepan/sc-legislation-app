"""Локальное сравнение вопроса с примерами намерений."""

import logging
import os
from functools import lru_cache
from pathlib import Path
from threading import Lock

import numpy as np

from .document_intent_examples import INTENT_EXAMPLES


_index_lock = Lock()
logger = logging.getLogger(__name__)


def _intent_path():
    override = os.environ.get("DOCUMENT_INTENT_MODEL_PATH", "").strip()
    if override:
        return Path(override).expanduser()
    data_home = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    return data_home / "ostis-documents" / "document-intents"


class IntentIndex:
    def __init__(self, path):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        options = ort.SessionOptions()
        options.intra_op_num_threads = 3
        options.inter_op_num_threads = 1
        self.encoder = ort.InferenceSession(str(path / "model.onnx"), sess_options=options,
                                           providers=["CPUExecutionProvider"])
        self.inputs = {item.name for item in self.encoder.get_inputs()}
        self.tokenizer = Tokenizer.from_file(str(path / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=128)
        self.tokenizer.enable_padding()
        self.labels = tuple(key for key, examples in INTENT_EXAMPLES.items() for _ in examples)
        prompts = [example for examples in INTENT_EXAMPLES.values() for example in examples]
        self.vectors = np.concatenate([
            self._encode(prompts[start:start + 16]) for start in range(0, len(prompts), 16)
        ])

    def _encode(self, texts):
        batch = self.tokenizer.encode_batch(texts, add_special_tokens=True)
        tokens = np.array([item.ids for item in batch], dtype=np.int64)
        mask = np.array([item.attention_mask for item in batch], dtype=np.int64)
        values = {"input_ids": tokens, "attention_mask": mask,
                  "token_type_ids": np.zeros_like(tokens)}
        tokens_vectors = self.encoder.run(None, {key: values[key] for key in self.inputs})[0]
        pooled = (tokens_vectors * mask[..., None]).sum(axis=1) / mask.sum(axis=1, keepdims=True)
        return pooled / np.maximum(np.linalg.norm(pooled, axis=1, keepdims=True), 1e-12)

    def rank(self, description):
        scores = {}
        similarity = self.vectors @ self._encode([description])[0]
        for label, score in zip(self.labels, similarity):
            scores[label] = max(scores.get(label, -1.0), float(score))
        return sorted(scores.items(), key=lambda item: item[1], reverse=True)


@lru_cache(maxsize=1)
def _load_index(path):
    if not all((path / name).is_file() for name in ("model.onnx", "tokenizer.json")):
        return None
    try:
        return IntentIndex(path)
    except Exception as exc:
        logger.warning("Смысловой подбор недоступен: %s", type(exc).__name__)
        return None


def rank_intents(description):
    if len(description.split()) < 3:
        return []
    with _index_lock:
        index = _load_index(_intent_path())
    if index is None:
        return []
    try:
        return index.rank(description)
    except Exception as exc:
        logger.warning("Ошибка смыслового подбора: %s", type(exc).__name__)
        return []
