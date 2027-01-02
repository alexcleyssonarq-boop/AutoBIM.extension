# -*- coding: utf-8 -*-
"""Testes do salvamento seguro de familias .rfa entre versoes do Revit."""

import os
import re
import sys
import tempfile
import unittest
from unittest import mock

EXT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
LIB_DIR = os.path.join(EXT_ROOT, "lib")
if LIB_DIR not in sys.path:
    sys.path.insert(0, LIB_DIR)

from Snippets import _rfa_save as rfa_save


class _FakeSaveAsOptions(object):
    def __init__(self):
        self.OverwriteExistingFile = False


class _FakeFamilyDoc(object):
    def __init__(self, payload=b"novo_rfa_2021", falhar_save=False):
        self.payload = payload
        self.falhar_save = falhar_save
        self.eventos = []
        self.saved_paths = []
        self.tmp_dirs = []
        self.overwrite_flags = []

    def SaveAs(self, path, opts):
        self.saved_paths.append(path)
        self.tmp_dirs.append(os.path.dirname(path))
        self.overwrite_flags.append(bool(opts.OverwriteExistingFile))
        self.eventos.append(("SaveAs", os.path.exists(path)))
        if self.falhar_save:
            raise RuntimeError("falha simulada no SaveAs")
        with open(path, "wb") as f:
            f.write(self.payload)

    def Close(self, save_changes):
        self.eventos.append(("Close", bool(save_changes)))


class TestRfaSave(unittest.TestCase):
    def test_destino_novo_salva_em_temp_fecha_e_move(self):
        with tempfile.TemporaryDirectory() as dest_dir:
            out_path = os.path.join(dest_dir, "sub", "AutoBIM_Porta.rfa")
            fdoc = _FakeFamilyDoc(b"conteudo_2021")

            rfa_save.salvar_e_fechar_familia_seguro(
                fdoc, out_path, save_as_options_cls=_FakeSaveAsOptions
            )

            self.assertEqual(len(fdoc.saved_paths), 1)
            saved_path = fdoc.saved_paths[0]
            self.assertNotEqual(os.path.abspath(saved_path), os.path.abspath(out_path))
            self.assertEqual(os.path.basename(saved_path), os.path.basename(out_path))
            self.assertEqual(fdoc.overwrite_flags, [True])
            self.assertEqual(fdoc.eventos, [("SaveAs", False), ("Close", False)])
            self.assertFalse(os.path.exists(fdoc.tmp_dirs[0]))

            self.assertTrue(os.path.isfile(out_path))
            with open(out_path, "rb") as f:
                self.assertEqual(f.read(), b"conteudo_2021")
            self.assertFalse(os.path.exists(out_path + ".autobim_tmp"))
            self.assertFalse(os.path.exists(out_path + ".autobim_bak"))

    def test_sobrescreve_existente_sem_passar_out_path_ao_saveas(self):
        with tempfile.TemporaryDirectory() as dest_dir:
            out_path = os.path.join(dest_dir, "AutoBIM_PORTA_Pivotante.rfa")
            with open(out_path, "wb") as f:
                f.write(b"antigo_revit_2026")

            fdoc = _FakeFamilyDoc(b"novo_revit_2021")
            rfa_save.salvar_e_fechar_familia_seguro(
                fdoc, out_path, save_as_options_cls=_FakeSaveAsOptions
            )

            self.assertNotEqual(os.path.abspath(fdoc.saved_paths[0]), os.path.abspath(out_path))
            self.assertEqual(fdoc.eventos[0], ("SaveAs", False))
            self.assertEqual(fdoc.eventos[1], ("Close", False))
            with open(out_path, "rb") as f:
                self.assertEqual(f.read(), b"novo_revit_2021")
            self.assertFalse(os.path.exists(fdoc.tmp_dirs[0]))
            self.assertFalse(os.path.exists(out_path + ".autobim_tmp"))
            self.assertFalse(os.path.exists(out_path + ".autobim_bak"))

    def test_falha_no_saveas_preserva_arquivo_existente_e_fecha_doc(self):
        with tempfile.TemporaryDirectory() as dest_dir:
            out_path = os.path.join(dest_dir, "AutoBIM_Porta.rfa")
            with open(out_path, "wb") as f:
                f.write(b"original_intacto")

            fdoc = _FakeFamilyDoc(falhar_save=True)
            with self.assertRaises(RuntimeError):
                rfa_save.salvar_e_fechar_familia_seguro(
                    fdoc, out_path, save_as_options_cls=_FakeSaveAsOptions
                )

            self.assertEqual(fdoc.eventos, [("SaveAs", False), ("Close", False)])
            self.assertFalse(os.path.exists(fdoc.tmp_dirs[0]))
            with open(out_path, "rb") as f:
                self.assertEqual(f.read(), b"original_intacto")

    def test_fallback_ironpython_sem_os_replace(self):
        with tempfile.TemporaryDirectory() as dest_dir:
            out_path = os.path.join(dest_dir, "AutoBIM_Janela.rfa")
            with open(out_path, "wb") as f:
                f.write(b"versao_2026")

            fdoc = _FakeFamilyDoc(b"versao_2021")
            real_getattr = getattr

            def fake_getattr(obj, name, default=None):
                if obj is os and name == "replace":
                    return None
                return real_getattr(obj, name, default)

            with mock.patch.object(rfa_save, "getattr", side_effect=fake_getattr, create=True):
                rfa_save.salvar_e_fechar_familia_seguro(
                    fdoc, out_path, save_as_options_cls=_FakeSaveAsOptions
                )

            with open(out_path, "rb") as f:
                self.assertEqual(f.read(), b"versao_2021")
            self.assertFalse(os.path.exists(out_path + ".autobim_tmp"))
            self.assertFalse(os.path.exists(out_path + ".autobim_bak"))

    def test_integracao_estatica_e_regras_ironpython(self):
        caminho_helper = os.path.join(LIB_DIR, "Snippets", "_rfa_save.py")
        with open(caminho_helper, "rb") as f:
            raw = f.read()
        self.assertFalse(raw.startswith(b"\xef\xbb\xbf"), "_rfa_save.py nao deve ter BOM")
        texto = raw.decode("utf-8")
        self.assertIsNone(re.search(r"\bf[\"']", texto), "_rfa_save.py nao deve usar f-strings")
        for proibido in ("OC_", "Oficina Criativa"):
            self.assertNotIn(proibido, texto)

        esq_path = os.path.join(LIB_DIR, "Snippets", "_esquadrias_gen.py")
        with open(esq_path, "r", encoding="utf-8") as f:
            esq_src = f.read()
        self.assertNotIn('os.path.join(os.path.dirname(out_path), "_subfamilias")', esq_src)
        self.assertIn("salvar_e_fechar_familia_seguro(", esq_src)
        self.assertGreaterEqual(esq_src.count('tempfile.mkdtemp(prefix=u"autobim_sub_")'), 2)

        for nome in ("_nichos_gen.py", "_conversor_blocos.py"):
            with open(os.path.join(LIB_DIR, "Snippets", nome), "r", encoding="utf-8") as f:
                src = f.read()
            self.assertIn("salvar_e_fechar_familia_seguro(", src)


if __name__ == "__main__":
    unittest.main()
