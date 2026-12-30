# -*- coding: utf-8 -*-
"""Atualização ZIP em uma cópia descartável da extensão."""

import json
import mmap
import os
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

LIB_DIR = str(Path(__file__).resolve().parents[2] / "lib")
if LIB_DIR not in sys.path:
    sys.path.insert(0, LIB_DIR)

from Snippets import _updater


class TestUpdater(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name)
        self.instalacao = self.temp / "AutoBIM.extension"
        self.fonte_relativa = Path("lib/assets/fonts/geist/Geist-SemiBold.ttf")
        self.fonte = self.instalacao / self.fonte_relativa
        self.fonte.parent.mkdir(parents=True)
        self.fonte.write_bytes(b"fonte original")
        self.versao = self.instalacao / "version.json"
        self.versao.write_text(json.dumps({"version": "1.1.7"}), encoding="utf-8")
        self.pacote = self.temp / "release.zip"

        def download(_url, destino):
            shutil.copyfile(str(self.pacote), destino)

        ambiente = patch.multiple(
            _updater, EXT_ROOT=str(self.instalacao), TEMP_DIR=str(self.temp),
            VERSION_JSON_PATH=str(self.versao),
            REMOTE_CACHE_PATH=str(self.temp / "cache.json"), _http_download_file=download,
        )
        ambiente.start()
        self.addCleanup(ambiente.stop)

    def _criar_pacote(self, fonte):
        with zipfile.ZipFile(str(self.pacote), "w") as zip_release:
            zip_release.writestr("AutoBIM.tab/bundle.yaml", b"#" * 1024)
            zip_release.writestr("version.json", json.dumps({"version": "1.1.8"}))
            zip_release.writestr(self.fonte_relativa.as_posix(), fonte)

    @unittest.skipUnless(os.name == "nt", "O bloqueio de truncamento por mapeamento é específico do Windows.")
    def test_preserva_fonte_identica_mapeada_no_windows(self):
        self._criar_pacote(b"fonte original")
        with self.fonte.open("rb") as arquivo:
            with mmap.mmap(arquivo.fileno(), 0, access=mmap.ACCESS_READ) as mapa:
                self.assertEqual(_updater.aplicar_atualizacao_zip("release"), "1.1.8")
                self.assertEqual(mapa[:], b"fonte original")
        self.assertEqual(self.fonte.read_bytes(), b"fonte original")

    def test_atualiza_fonte_diferente_com_o_mesmo_tamanho(self):
        self._criar_pacote(b"fonte alterada")
        self.assertEqual(_updater.aplicar_atualizacao_zip("release"), "1.1.8")
        self.assertEqual(self.fonte.read_bytes(), b"fonte alterada")
