"""Train the invoice Transformer against independently labelled synthetic text."""

import argparse
import random
from collections import Counter

import torch
from torch import nn
from torch.nn.utils.rnn import pad_sequence

from src.transformer_ner import (
    HEADER_FIELDS, ITEM_FIELDS, LABELS, MODEL_PATH, TOKEN_PATTERN, UNKNOWN, WINDOW,
    InvoiceTransformer, extraer_entidades_transformer, token_key,
)


def make_example(rng, template=None):
    parts, entities = [], []
    offset = 0
    fields = dict.fromkeys(HEADER_FIELDS, "")
    expected_items = []

    def append(text, label=None):
        nonlocal offset
        parts.append(text)
        if label:
            entities.append((offset, offset + len(text), label))
            if label in fields:
                fields[label] = text
        offset += len(text)

    def field(prefix, label, value, separator="\n"):
        append(prefix + ": ")
        append(value, label)
        append(separator)

    def name():
        words = rng.sample(
            ("Aurora", "Horizonte", "Mistral", "Nevado", "Digital", "Costanera",
             "Canelo", "Talleres", "Servicios", "Comercial", "Andes", "Plata",
             "Martín", "Sol", "Ingeniería", "Sur", "Norte", "Nube", "Circular"),
            rng.randint(1, 4),
        )
        return " ".join(words)

    def rut():
        return f"{rng.randint(10, 99)}.{rng.randrange(1000):03}.{rng.randrange(1000):03}-{rng.choice('0123456789K')}"

    def address():
        city = rng.choice(("Santiago", "Valparaíso", "Maipú", "Las Condes", "Talca", "Viña del Mar"))
        return f"{rng.choice(('Av.', 'Calle', 'Pasaje'))} {name()} {rng.randint(1, 8000)}, {city}"

    def money(amount):
        return "$" + f"{amount:,}".replace(",", ".")

    template = rng.randrange(3) if template is None else template
    if rng.random() < .2:
        append("Documento tributario electrónico\n")
    field(rng.choice(("FACTURA", "Factura", "Factura N°")), "factura_num",
          f"F-{rng.randint(2020, 2030)}-{rng.randint(1, 999):03}")
    field(rng.choice(("Fecha", "Fecha", "Fecha de emisión")), "fecha",
          f"{rng.randint(1, 28):02}/{rng.randint(1, 12):02}/{rng.randint(2020, 2030)}")
    if template == 2:
        append("Datos del Emisor:\n")
    field(rng.choice(("Empresa", "Empresa", "Emisor")), "empresa",
          name() + rng.choice((" SpA", " S.A.", " Ltda.", "")), separator="    " if template != 2 else "\n")
    field("RUT", "rut_empresa", rut())
    if rng.random() > .05:
        field("Dirección", "dir_empresa", address())
    append(rng.choice(("Datos del Cliente:\n", "Datos del Cliente:\n", "\nReceptor:\n")))
    field(rng.choice(("Nombre", "Nombre", "Razón social")), "cliente", name())
    field("RUT", "rut_cliente", rut())
    if rng.random() > .05:
        field("Dirección", "dir_cliente", address())

    append(rng.choice(("Detalle de Items:\n", "Detalle de Productos / Servicios:\n")))
    append(rng.choice(("Producto Cant Precio Unit Subtotal\n", "Producto Cantidad Precio Subtotal\n")))
    if template == 1:
        append("Subtotal\n")
    subtotal = 0
    for _ in range(rng.randint(1, 4)):
        quantity = rng.randint(1, 25)
        unit_price = rng.randint(21, 4000) * 100
        line_total = quantity * unit_price
        subtotal += line_total
        values = (name() + rng.choice((" inalámbrico", " Modelo AX", " (hrs)", "")),
                  str(quantity), money(unit_price), money(line_total))
        expected_items.append(dict(zip(ITEM_FIELDS, values, strict=True)))
        for index, (label, value) in enumerate(zip(ITEM_FIELDS, values, strict=True)):
            append(value, label)
            append("\n" if template == 1 or index == 3 else " ")

    tax = 0 if rng.randrange(4) == 0 else round(subtotal * .19)
    field(rng.choice(("Total Neto", "Total Neto", "Neto")), "total_neto", money(subtotal))
    field("IVA", "iva", money(tax))
    field(rng.choice(("Total Final", "Total Final", "Total a pagar")), "total_final", money(subtotal + tax))
    if rng.random() < .5:
        append("Documento simulado para ejercicios de extracción de entidades - dataset académico.")
    return "".join(parts), entities, fields, expected_items


def encode(example, vocabulary):
    text, spans, _, _ = example
    token_ids, labels = [], []
    for token in TOKEN_PATTERN.finditer(text):
        token_ids.append(vocabulary.get(token_key(token.group()), UNKNOWN))
        label = next((label for start, end, label in spans if start <= token.start() < end), "O")
        labels.append(LABELS.index(label))
    if len(token_ids) > WINDOW:
        raise ValueError("El ejemplo de entrenamiento supera la ventana del modelo")
    return torch.tensor(token_ids), torch.tensor(labels)


def train(examples, epochs, seed):
    rng = random.Random(seed)
    torch.manual_seed(seed)
    counts = Counter(token_key(match.group()) for text, *_ in examples for match in TOKEN_PATTERN.finditer(text))
    vocabulary = {word: index for index, word in enumerate(sorted(word for word in counts if counts[word] >= 3), 2)}
    data = [encode(example, vocabulary) for example in examples]
    oov_candidates = torch.tensor([
        vocab_id for key, vocab_id in vocabulary.items()
        if key.isalpha() and counts[key] < len(examples) * 2
    ])
    text_field_ids = torch.tensor([
        LABELS.index(field)
        for field in ("empresa", "cliente", "dir_empresa", "dir_cliente", "producto")
    ])
    model = InvoiceTransformer(len(vocabulary) + 2)
    optimizer = torch.optim.AdamW(model.parameters(), lr=.002)
    loss_function = nn.CrossEntropyLoss(ignore_index=-100)
    for epoch in range(epochs):
        rng.shuffle(data)
        for start in range(0, len(data), 32):
            token_ids, labels = zip(*data[start:start + 32], strict=True)
            inputs = pad_sequence(token_ids, batch_first=True)
            targets = pad_sequence(labels, batch_first=True, padding_value=-100)
            text_fields = torch.isin(targets, text_field_ids)
            unknown_words = text_fields & torch.isin(inputs, oov_candidates) & (torch.rand(inputs.shape) < .35)
            inputs[unknown_words] = UNKNOWN
            optimizer.zero_grad()
            loss = loss_function(model(inputs).transpose(1, 2), targets)
            loss.backward()
            optimizer.step()
        if (epoch + 1) % 5 == 0:
            print(f"Época {epoch + 1}/{epochs} · pérdida del último lote {loss.item():.4f}", flush=True)

    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    torch.save({
        "vocabulary": vocabulary,
        "weights": {name: tensor.half() for name, tensor in model.state_dict().items()},
    }, MODEL_PATH)


def evaluate(examples):
    matches = item_matches = 0
    for text, _, fields, items in examples:
        predictions = extraer_entidades_transformer(text)
        matches += sum(predictions[field] == value for field, value in fields.items())
        item_matches += predictions["items"] == items
    headers = len(examples) * len(HEADER_FIELDS)
    print(f"Cabeceras exactas: {matches}/{headers}. Listas de ítems exactas: {item_matches}/{len(examples)}.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--epochs", type=int, default=35)
    parser.add_argument("--seed", type=int, default=37)
    parser.add_argument("--evaluate-only", action="store_true")
    args = parser.parse_args()
    if args.epochs < 1 or args.seed == 913:
        parser.error("Usa al menos una época y una semilla distinta de la reservada para evaluación (913).")
    torch.set_num_threads(2)
    if not args.evaluate_only:
        training_rng = random.Random(args.seed)
        train([make_example(training_rng) for _ in range(640)], args.epochs, args.seed)
    evaluation_rng = random.Random(913)
    evaluate([make_example(evaluation_rng) for _ in range(160)])


if __name__ == "__main__":
    main()
