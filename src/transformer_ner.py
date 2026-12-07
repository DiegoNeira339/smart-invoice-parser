"""Local token classification over text from digital invoices."""

import re
from collections import defaultdict
from functools import lru_cache
from heapq import nlargest
from itertools import product
from pathlib import Path

import torch
from torch import nn

MODEL_PATH = Path(__file__).resolve().parents[1] / "models" / "invoice_ner.pt"
WINDOW = 192
STRIDE = 128
PAD, UNKNOWN = 0, 1
HEADER_FIELDS = (
    "factura_num", "fecha", "empresa", "rut_empresa", "dir_empresa",
    "cliente", "rut_cliente", "dir_cliente", "total_neto", "iva", "total_final",
)
ITEM_FIELDS = ("producto", "cantidad", "precio_unitario", "subtotal_item")
LABELS = ("O", *HEADER_FIELDS, *ITEM_FIELDS)
ADDRESS_LABELS = {"dir_empresa", "dir_cliente"}
RUT_FIELDS = ("rut_empresa", "rut_cliente")
RUT_INDICES = [LABELS.index(field) for field in RUT_FIELDS]
TOKEN_PATTERN = re.compile(r"\n|[^\s:]+|:")
DIGIT_PATTERN = re.compile(r"\d+")
CURRENCY_PATTERN = re.compile(r"\$\d+(?:\.\d{3})*(?:,\d+)?")


def token_key(word):
    if CURRENCY_PATTERN.fullmatch(word):
        return "$0"
    return DIGIT_PATTERN.sub("0", word.casefold())


class InvoiceTransformer(nn.Module):
    def __init__(self, vocabulary_size):
        super().__init__()
        self.tokens = nn.Embedding(vocabulary_size, 32, padding_idx=PAD)
        self.positions = nn.Embedding(WINDOW, 32)
        self.local_context = nn.Conv1d(32, 32, kernel_size=7, padding=3)
        layer = nn.TransformerEncoderLayer(
            d_model=32, nhead=4, dim_feedforward=64, dropout=0.1,
            batch_first=True,
        )
        self.encoder = nn.TransformerEncoder(layer, num_layers=2, enable_nested_tensor=False)
        self.classifier = nn.Linear(32, len(LABELS))

    def forward(self, inputs):
        positions = torch.arange(inputs.shape[1], device=inputs.device)
        embeddings = self.tokens(inputs)
        local = self.local_context(embeddings.transpose(1, 2)).transpose(1, 2)
        context = embeddings + local + 0.1 * self.positions(positions)
        encoded = self.encoder(context, src_key_padding_mask=inputs.eq(PAD))
        return self.classifier(encoded)


@lru_cache(maxsize=1)
def load_model():
    checkpoint = torch.load(MODEL_PATH, map_location="cpu", weights_only=True)
    vocabulary = checkpoint["vocabulary"]
    model = InvoiceTransformer(len(vocabulary) + 2)
    model.load_state_dict(checkpoint["weights"])
    return model.eval(), vocabulary


def predict(model, token_ids):
    # Keep neighboring context across windows and prefer the most central score.
    predictions = []
    overlap_margin = (WINDOW - STRIDE) // 2
    with torch.inference_mode():
        for start in range(0, len(token_ids), STRIDE):
            end = min(start + WINDOW, len(token_ids))
            inputs = torch.tensor([token_ids[start:end]], dtype=torch.long)
            output = model(inputs)[0].softmax(dim=-1)
            left = overlap_margin if start else 0
            right = len(output) - overlap_margin if end < len(token_ids) else len(output)
            window = output[left:right]
            scores, labels = window.max(dim=-1)
            predictions.extend(zip(
                labels.tolist(), scores.tolist(), window[:, RUT_INDICES].tolist(), strict=True
            ))
            if end == len(token_ids):
                break
    return predictions


def labelled_spans(text, tokens, predictions):
    current_group = "O"
    first = last = 0
    scores = defaultdict(float)
    size = 0
    for token, (index, confidence, _) in zip(tokens, predictions, strict=True):
        label = LABELS[index] if token.group() != "\n" and confidence >= 0.6 else "O"
        # An address can contain a generic prefix that the model associates with
        # the other party. Assign adjacent address tokens using their pooled scores.
        group = "address" if label in ADDRESS_LABELS else label
        if group != current_group:
            if current_group != "O":
                best = max(scores, key=scores.__getitem__)
                yield best, text[first:last], scores[best] / size
            current_group = group
            first = token.start()
            scores.clear()
            size = 0
        last = token.end()
        scores[label] += confidence
        size += 1
    if current_group != "O":
        best = max(scores, key=scores.__getitem__)
        yield best, text[first:last], scores[best] / size


def decode_ruts(tokens, predictions):
    # Score the two roles jointly so a token cannot fill both RUT fields.
    candidates = [[], []]
    for token_index, (_, _, role_scores) in enumerate(predictions):
        if sum(role_scores) < 0.6:
            continue
        for role, score in enumerate(role_scores):
            if score >= 0.25:
                candidates[role].append((score, token_index))

    issuer = [*nlargest(2, candidates[0]), (0, -1)]
    customer = [*nlargest(2, candidates[1]), (0, -2)]
    assignments = ((a, b) for a, b in product(issuer, customer) if a[1] != b[1])
    chosen = max(assignments, key=lambda pair: pair[0][0] + pair[1][0])
    return {
        field: tokens[index].group() if index >= 0 else ""
        for field, (_, index) in zip(RUT_FIELDS, chosen, strict=True)
    }


def extraer_entidades_transformer(texto):
    result = dict.fromkeys(HEADER_FIELDS, "")
    best_scores = {}
    items = []
    current_item = {}
    tokens = list(TOKEN_PATTERN.finditer(texto))
    if tokens:
        model, vocabulary = load_model()
        token_ids = [vocabulary.get(token_key(token.group()), UNKNOWN) for token in tokens]
        predictions = predict(model, token_ids)
        result.update(decode_ruts(tokens, predictions))
        for label, value, confidence in labelled_spans(texto, tokens, predictions):
            if label in RUT_FIELDS:
                continue
            if label in result and confidence > best_scores.get(label, 0):
                result[label] = value
                best_scores[label] = confidence
            elif label == "producto":
                current_item = {"producto": value}
            elif current_item and label in ITEM_FIELDS:
                if label != ITEM_FIELDS[len(current_item)]:
                    current_item = {}
                    continue
                current_item[label] = value
                if len(current_item) == len(ITEM_FIELDS):
                    items.append(current_item)
                    current_item = {}

    result.update(items[0] if items else dict.fromkeys(ITEM_FIELDS, ""))
    result["items"] = items
    return result
