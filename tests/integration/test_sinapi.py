# -*- coding: utf-8 -*-
import io
import os
import sys
import unittest
import zipfile
from decimal import Decimal

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../lib")))
from Snippets import _orcamento as orc
from Snippets import _sinapi as sinapi


def pacote_teste():
    ns = sinapi.NS[1:-1]
    livro = io.BytesIO()
    with zipfile.ZipFile(livro, "w") as z:
        z.writestr("xl/workbook.xml", (
            '<workbook xmlns="{}" xmlns:r="{}"><sheets>'
            '<sheet name="CSD" r:id="rId1"/></sheets></workbook>'
        ).format(ns, sinapi.REL[1:].split("}")[0]))
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<Relationships><Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>')
        z.writestr("xl/worksheets/sheet1.xml", (
            '<worksheet xmlns="{}"><sheetData>'
            '<row r="3"><c r="B3" t="inlineStr"><is><t>11/2026</t></is></c></row>'
            '<row r="9"><c r="BC9" t="inlineStr"><is><t>SP</t></is></c></row>'
            '<row r="10"><c r="BC10" t="inlineStr"><is><t>Custo (R$)</t></is></c></row>'
            '<row r="11"><c r="B11"><f>HYPERLINK("#",104658)</f><v>0</v></c>'
            '<c r="C11" t="inlineStr"><is><t>Piso</t></is></c>'
            '<c r="D11" t="inlineStr"><is><t>M2</t></is></c><c r="BC11"><v>208.46</v></c></row>'
            '<row r="12"><c r="B12"><v>1234</v></c>'
            '<c r="D12" t="inlineStr"><is><t>M2</t></is></c><c r="BC12"><v>0</v></c></row>'
            '</sheetData></worksheet>'
        ).format(ns))
    pacote = io.BytesIO()
    with zipfile.ZipFile(pacote, "w") as z:
        z.writestr("SINAPI_Referencia_2026_11.xlsx", livro.getvalue())
    return pacote


class TestSinapi(unittest.TestCase):
    def test_importa_codigo_formula_custo_e_referencia(self):
        base = sinapi.carregar_base(pacote_teste(), "SP", "CSD", "11/2026")
        preco = sinapi.preco_vinculado(base, "104658", "m2")
        self.assertEqual(preco["preco_unitario"], Decimal("208.46"))
        self.assertEqual((preco["uf"], preco["competencia"]), ("SP", "11/2026"))
        self.assertIsNone(sinapi.preco_vinculado(base, "104658", "m"))
        self.assertIsNone(sinapi.preco_vinculado(base, "1234", "m2")["preco_unitario"])
        with self.assertRaises(ValueError):
            sinapi.carregar_base(pacote_teste(), "RJ", "CSD", "11/2026")

    def test_precifica_tipo_vinculado_sem_confundir_homonimos(self):
        base = sinapi.carregar_base(pacote_teste(), "SP", "CSD", "11/2026")
        preco = sinapi.preco_vinculado(base, "104658", "m2")
        comum = dict(ambiente_id=1, ambiente="Sala", pavimento="Nivel", compartilhado=False,
                     categoria="piso", unidade="m2", tipo="Piso", quantidade=Decimal("1"))
        linhas = orc.consolidar([dict(comum, elemento=1, tipo_uid="A"), dict(comum, elemento=2, tipo_uid="B")],
                                True, 0, {}, {("piso", "A", "m2"): preco})
        self.assertEqual([r["subtotal"] for r in linhas], [Decimal("208.46"), None])

    def test_ironpython_referencia_system_xml_antes_do_xmlreader(self):
        # No Revit 2021, se o namespace System.Xml for materializado so com
        # o System.Xml.Linq, um AddReference tardio nao expoe o XmlReader e
        # a importacao falha com "Cannot import name XmlReader". A referencia
        # precisa vir antes da do Linq, com fallback via XDocument.
        caminho = os.path.join(os.path.dirname(__file__), "../../lib/Snippets/_sinapi.py")
        with io.open(caminho, encoding="utf-8") as arquivo:
            fonte = arquivo.read()
        self.assertLess(fonte.index('AddReference("System.Xml")'),
                        fonte.index('AddReference("System.Xml.Linq")'))
        self.assertLess(fonte.index('AddReference("System.Xml")'),
                        fonte.index("from System.Xml import XmlReader"))
        self.assertIn("except ImportError:", fonte)
        self.assertIn("XDocument.Load(dados)", fonte)

    def test_descoberta_filtra_xlsx_e_ordena_competencias(self):
        html = "SINAPI-2026-11-formato-xlsx SINAPI-2026-12-formato-pdf SINAPI-2027-01-formato-xlsx"
        self.assertEqual(sinapi.referencias_portal(html), [("2027", "01"), ("2026", "11")])
