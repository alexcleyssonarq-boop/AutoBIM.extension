# -*- coding: utf-8 -*-
import os
import sys
import tempfile
import unittest
import zlib

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
LIB_DIR = os.path.join(ROOT_DIR, "lib")
if LIB_DIR not in sys.path:
    sys.path.insert(0, LIB_DIR)

from Snippets import _conferencia_memorial as conf
from Snippets import _memorial_extrator as me
from Snippets import _pdf_texto as pdf


def montar_pdf(objetos):
    """PDF minimo com objetos (numero, corpo_bytes) e xref simples."""
    saida = [b"%PDF-1.4\n"]
    for numero, corpo in objetos:
        saida.append(u"{0} 0 obj\n".format(numero).encode("latin-1") + corpo + b"\nendobj\n")
    saida.append(b"trailer << /Root 1 0 R >>\n%%EOF\n")
    return b"".join(saida)


def stream_pdf(conteudo, comprimir=True, extra_dic=b""):
    if comprimir:
        dados = zlib.compress(conteudo)
        return b"<< /Length " + str(len(dados)).encode("latin-1") + b" /Filter /FlateDecode " + extra_dic + b">>\nstream\n" + dados + b"\nendstream"
    return b"<< /Length " + str(len(conteudo)).encode("latin-1") + b" " + extra_dic + b">>\nstream\n" + conteudo + b"\nendstream"


class TestPdfTexto(unittest.TestCase):
    def test_texto_simples_comprimido_e_acentos_winansi(self):
        conteudo = ("BT /F1 12 Tf (Sala de Estar: piso em porcelanato, rodap\\351 de 10 cm.) Tj ET\n"
                    "BT /F1 12 Tf (Banheiro: revestimento cer\\342mico at\\351 2,60 m.) Tj ET").encode("latin-1")
        dados = montar_pdf([
            (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
            (2, b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>"),
            (3, b"<< /Type /Page /Parent 2 0 R /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>"),
            (4, stream_pdf(conteudo)),
            (5, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"),
        ])
        texto, meta = pdf.extrair_texto_pdf_bytes(dados)
        self.assertIn(u"Sala de Estar: piso em porcelanato, rodapé de 10 cm.", texto)
        self.assertIn(u"cerâmico até 2,60 m", texto)
        self.assertEqual(meta["streams_texto"], 1)
        recs = me.extrair_receitas_heuristica(texto)
        self.assertEqual([r["meta"]["nome"] for r in recs], [u"Sala de Estar", u"Banheiro"])
        self.assertAlmostEqual(recs[0]["rodape"]["altura_cm"], 10.0, places=1)

    def test_tj_com_espacamento_e_hex(self):
        conteudo = b"BT /F1 12 Tf [(Cozinha:) -300 (piso em) -300 (madeira laminada.)] TJ ET\nBT <51756172746F3A20666F72726F20646520676573736F2E> Tj ET"
        dados = montar_pdf([(4, stream_pdf(conteudo, comprimir=False))])
        texto, _meta = pdf.extrair_texto_pdf_bytes(dados)
        self.assertIn(u"Cozinha: piso em madeira laminada.", texto)
        self.assertIn(u"Quarto: forro de gesso.", texto)

    def test_tounicode_bfchar(self):
        cmap = (b"/CIDInit /ProcSet findresource begin 12 dict begin begincmap\n"
                b"1 begincodespacerange <0000> <FFFF> endcodespacerange\n"
                b"3 beginbfchar <0001> <0053> <0002> <0061> <0003> <006C> endbfchar\n"
                b"1 beginbfrange <0004> <0006> <0061> endbfrange\nendcmap end end")
        conteudo = b"BT /F1 12 Tf <000100020003000400050006000100020003000400050006> Tj ET"
        dados = montar_pdf([
            (3, b"<< /Type /Page /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>"),
            (4, stream_pdf(conteudo)),
            (5, b"<< /Type /Font /Subtype /Type0 /BaseFont /X /ToUnicode 6 0 R >>"),
            (6, stream_pdf(cmap)),
        ])
        texto, meta = pdf.extrair_texto_pdf_bytes(dados)
        self.assertEqual(texto, u"SalabcSalabc")
        self.assertTrue(meta["tounicode"])

    def test_sem_texto_escaneado_e_protegido(self):
        dados = montar_pdf([(4, stream_pdf(b"q 100 0 0 100 0 0 cm /Im1 Do Q"))])
        with self.assertRaises(pdf.PdfSemTexto):
            pdf.extrair_texto_pdf_bytes(dados)
        with self.assertRaises(pdf.PdfInvalido):
            pdf.extrair_texto_pdf_bytes(b"nao e pdf")
        protegido = montar_pdf([(1, b"<< /Type /Catalog >>")]) + b"trailer << /Encrypt 9 0 R >>"
        with self.assertRaises(pdf.PdfInvalido):
            pdf.extrair_texto_pdf_bytes(protegido)

    def test_extrair_de_arquivo_pdf_e_conferir(self):
        conteudo = b"BT /F1 12 Tf (Sala: piso em porcelanato acetinado.) Tj ET"
        dados = montar_pdf([(4, stream_pdf(conteudo))])
        with tempfile.TemporaryDirectory() as tmp:
            caminho = os.path.join(tmp, "memorial.pdf")
            with open(caminho, "wb") as f:
                f.write(dados)
            recs, modo, avisos = me.extrair_de_arquivo(caminho, usar_langextract=False)
            self.assertEqual(modo, u"local")
            self.assertTrue(any(u"PDF lido" in a for a in avisos))
            self.assertEqual(recs[0]["piso"]["tipo_nome"], u"porcelanato acetinado")
            with self.assertRaises(ValueError):
                me.ler_arquivo_memorial(os.path.join(tmp, "memorial.docx"))

        class Sala(object):
            room_id = 42

        ambientes = [dict(room=Sala(), nome=u"Sala", numero=u"101")]
        inspecoes = {42: dict(valido=True, room_id=42, detectados={
            "piso": dict(tipo_nome=u"Madeira laminada", material_nome=u"Madeira")})}
        resultado = conf.conferir_receitas(None, recs, ambientes=ambientes, inspecoes=inspecoes)
        self.assertEqual(resultado["total"], 1)
        self.assertEqual(resultado["divergencias"], 1)
        self.assertEqual(resultado["verificacoes"][0]["estado"], u"Divergência de identificação")
        self.assertEqual(resultado["verificacoes"][0]["room_id"], 42)
        sem = conf.conferir_receitas(None, recs, ambientes=[], inspecoes={})
        self.assertEqual(len(sem["sem_associacao"]), 1)

    def test_sem_prefixo_rb_incompativel_ironpython27(self):
        # Regressao lote 3: rb"..." e SyntaxError no IronPython 2.7 do
        # Revit (validacao 2021); o prefixo compativel e br"...".
        import re as _re
        for nome in ("_pdf_texto.py", "_memorial_extrator.py",
                     "_conferencia_memorial.py", "_routes_api.py"):
            caminho = os.path.join(LIB_DIR, "Snippets", nome)
            with open(caminho, "rb") as f:
                fonte = f.read().decode("utf-8")
            self.assertIsNone(
                _re.search(r"(?:^|[\s(\[=,:])rb['\"]", fonte),
                u"prefixo rb incompativel com IronPython 2.7 em " + nome)
            self.assertNotIn(
                '"br"', fonte,
                u"modo br invalido (open) em " + nome)


if __name__ == "__main__":
    unittest.main()
