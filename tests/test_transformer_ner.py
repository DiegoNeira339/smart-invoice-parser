import unittest

import torch

from src.transformer_ner import extraer_entidades_transformer


class TransformerInvoiceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        torch.set_num_threads(2)

    def test_extracts_invoice_with_alternative_labels_and_two_items(self):
        invoice = """Factura N°: F-2026-042
Fecha de emisión: 07/12/2026
Datos del Emisor:
Emisor: Bruma SpA
RUT: 12.345.678-5
Receptor:
Razón social: Alondra Azul
RUT: 11.111.111-1
Dirección: Calle Roble 789, Santiago
Detalle de Items:
Producto Cant Precio Unit Subtotal
Cuaderno Artesanal 2 $5.000 $10.000
Lápiz Grafito 1 $1.000 $1.000
Neto: $11.000
IVA: $0
Total a pagar: $11.000"""
        data = extraer_entidades_transformer(invoice)

        self.assertEqual(data["factura_num"], "F-2026-042")
        self.assertEqual(data["empresa"], "Bruma SpA")
        self.assertEqual(data["rut_empresa"], "12.345.678-5")
        self.assertEqual(data["cliente"], "Alondra Azul")
        self.assertEqual(data["dir_empresa"], "")
        self.assertEqual(data["iva"], "$0")
        self.assertEqual(data["total_final"], "$11.000")
        self.assertEqual(data["items"], [
            {"producto": "Cuaderno Artesanal", "cantidad": "2",
             "precio_unitario": "$5.000", "subtotal_item": "$10.000"},
            {"producto": "Lápiz Grafito", "cantidad": "1",
             "precio_unitario": "$1.000", "subtotal_item": "$1.000"},
        ])
