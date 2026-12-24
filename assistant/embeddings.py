"""Lokalny multilingual-e5-small, ONNX INT8, 384 wymiary."""

from functools import lru_cache

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer


@lru_cache(maxsize=1)
def model():
    tokenizer = Tokenizer.from_file("model/tokenizer.json")
    tokenizer.enable_padding(pad_id=1, pad_token="<pad>")
    tokenizer.enable_truncation(max_length=512)
    options = ort.SessionOptions()
    options.intra_op_num_threads = 6
    session = ort.InferenceSession(
        "model/model_quantized.onnx", options, providers=["CPUExecutionProvider"]
    )
    return tokenizer, session


def embed(texts: list[str], *, query=False) -> list[str]:
    tokenizer, session = model()
    prefix = "query: " if query else "passage: "
    tokens = tokenizer.encode_batch([prefix + t for t in texts])
    mask = np.array([t.attention_mask for t in tokens], dtype=np.int64)
    inputs = {
        "input_ids": np.array([t.ids for t in tokens], dtype=np.int64),
        "attention_mask": mask,
        "token_type_ids": np.zeros_like(mask),
    }
    hidden = session.run(None, {v.name: inputs[v.name] for v in session.get_inputs()})[0]
    pooled = (hidden * mask[:, :, None]).sum(axis=1) / mask.sum(axis=1, keepdims=True)
    pooled /= np.linalg.norm(pooled, axis=1, keepdims=True)
    return [str(row.tolist()) for row in pooled]
