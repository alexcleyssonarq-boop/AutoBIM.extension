# -*- coding: utf-8 -*-
import csv
import io
import os
import re
import sys
import tempfile
import unittest
from decimal import Decimal

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../lib")))
from Snippets import _orcamento as orc


class TestOrcamento(unittest.TestCase):
    def registro(self, ambiente, eid=10):
        return dict(ambiente_id=ambiente, ambiente="Sala {}".format(ambiente),
                    elemento=eid, pavimento=u"Térreo", categoria="piso", tipo="Porcelanato",
                    unidade="m2", quantidade=Decimal("10"), compartilhado=False)

    def test_compartilhado_nao_duplica_area_e_perdas_integram_subtotal(self):
        dados = [self.registro(1), self.registro(2)]
        precos = {("piso", "porcelanato", "m2"): dict(
            preco_unitario=Decimal("99.50"), codigo="A01", fonte="Tabela local")}
        por_ambiente = orc.consolidar(dados, False, "10", precos)
        self.assertEqual(len(por_ambiente), 2)
        self.assertTrue(all(linha["quantidade"] is None for linha in por_ambiente))
        linha = orc.consolidar(dados, True, "10", precos)[0]
        self.assertEqual(linha["quantidade_com_perda"], Decimal("11"))
        self.assertEqual(linha["subtotal"], Decimal("1094.50"))
        self.assertEqual(linha["ids_ambientes"], [1, 2])
        self.assertEqual(linha["ids_elementos"], [10])

    def test_importa_precos_e_exporta_identificadores_sem_executar_formula(self):
        with tempfile.TemporaryDirectory() as pasta:
            arquivo = os.path.join(pasta, "precos.csv")
            with open(arquivo, "w", encoding="utf-8-sig") as f:
                f.write(";".join(orc.CAMPOS_PRECO) + "\n")
                f.write(u'piso;Porcelanato;m2;C01;"Piso; assentado";1.234,50;SINAPI local\n')
            precos = orc.ler_precos(arquivo)
            destino = os.path.join(pasta, "saida.csv")
            linhas = orc.consolidar([self.registro(1)], True, 0, precos)
            orc.exportar_csv(destino, linhas, "=1+1", u"Fase nova")
            with open(destino, encoding="utf-8-sig") as f:
                linha = next(csv.DictReader(f, delimiter=";"))
            self.assertEqual(linha["projeto"], "'=1+1")
            self.assertEqual(linha["ids_elementos"], "10")
            self.assertEqual(linha["subtotal"], "12345,00")
            self.assertEqual(linha["descricao"], "Piso; assentado")

    def test_decimal_br_sem_format_spec_com_precisao(self):
        # No IronPython 2.7, format spec com precisao sobre Decimal levanta
        # "Precision not allowed in integer format specifier" ao calcular
        # na janela; o CPython nao reproduz, entao a fonte e verificada.
        self.assertEqual(orc.decimal_br(None), u"")
        self.assertEqual(orc.decimal_br(Decimal("208.46"), 2), u"208,46")
        self.assertEqual(orc.decimal_br(Decimal("208.46")), u"208,460")
        self.assertEqual(orc.decimal_br(208, 2), u"208,00")
        self.assertEqual(orc.decimal_br(208.4, 2), u"208,40")
        self.assertEqual(orc.decimal_br(Decimal("-208.465"), 2), u"-208,47")
        self.assertEqual(orc.decimal_br(Decimal("208.5"), 0), u"209")
        base = os.path.join(os.path.dirname(__file__), "../../lib/Snippets")
        for nome in ("_orcamento.py", "_orcamento_ui.py", "_sinapi.py"):
            with io.open(os.path.join(base, nome), encoding="utf-8") as arquivo:
                fonte = arquivo.read()
            self.assertIsNone(re.search(r"\{:\.[0-9%]", fonte), nome)
