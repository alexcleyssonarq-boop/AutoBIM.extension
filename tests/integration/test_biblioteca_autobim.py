# -*- coding: utf-8 -*-
"""Testes de integracao para Biblioteca AutoBIM e reorganizacao da ribbon."""

import ast
import builtins
import os
import re
import shutil
import tempfile
import types
import unittest
import xml.etree.ElementTree as ET


REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
LIB_DIR = os.path.join(REPO_ROOT, "lib")
if LIB_DIR not in sys.path if "sys" in globals() else []:
    pass

import sys
if LIB_DIR not in sys.path:
    sys.path.insert(0, LIB_DIR)


def _install_stubs():
    clr_mod = types.ModuleType("clr")
    clr_mod.AddReference = lambda *a, **kw: None
    sys.modules["clr"] = clr_mod

    db_mod = types.ModuleType("Autodesk.Revit.DB")
    db_mod.Transaction = object
    db_mod.Family = object
    sys.modules["Autodesk"] = types.ModuleType("Autodesk")
    sys.modules["Autodesk.Revit"] = types.ModuleType("Autodesk.Revit")
    sys.modules["Autodesk.Revit.DB"] = db_mod

    forms_mod = types.ModuleType("pyrevit.forms")
    forms_mod.WPFWindow = type("WPFWindow", (object,), {})
    forms_mod.alert = lambda *a, **kw: None
    pyrevit_mod = types.ModuleType("pyrevit")
    pyrevit_mod.forms = forms_mod
    sys.modules["pyrevit"] = pyrevit_mod
    sys.modules["pyrevit.forms"] = forms_mod

    builtins.unicode = str


class TestBibliotecaAutoBIM(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _install_stubs()
        import Snippets._biblioteca_autobim as bib
        cls.bib = bib

    def test_ribbon_sem_ampersand_e_painel_criacao_biblioteca(self):
        tab_dir = os.path.join(REPO_ROOT, "AutoBIM.tab")
        with open(os.path.join(tab_dir, "bundle.yaml"), "r", encoding="utf-8") as ft:
            tab_txt = ft.read()
        self.assertIn("Criação e Biblioteca", tab_txt)

        # Nenhum bundle.yaml da ribbon pode conter '&'
        for root_dir, _, files in os.walk(tab_dir):
            for fn in files:
                if fn.lower() == "bundle.yaml":
                    fp = os.path.join(root_dir, fn)
                    with open(fp, "r", encoding="utf-8") as fb:
                        txt_b = fb.read()
                    self.assertNotIn("&", txt_b, "Caractere '&' encontrado em: " + fp)

        painel_dir = os.path.join(tab_dir, "Criação e Biblioteca.panel")
        self.assertTrue(os.path.isdir(painel_dir))
        with open(os.path.join(painel_dir, "bundle.yaml"), "r", encoding="utf-8") as fp_b:
            painel_txt = fp_b.read()
        for cmd in ("BibliotecaAutoBIM", "GeradorEsquadrias", "CriadorMateriais"):
            self.assertIn(cmd, painel_txt)
            self.assertTrue(os.path.isdir(os.path.join(painel_dir, cmd + ".pushbutton")))

        for menu, comandos in (
            ("ConversaoBlocos", ("ConversorBlocos", "FurarComBloco")),
            ("EscadasProtecoes", ("GeradorEscadas", "GeradorRampas", "GeradorGuardaCorpos")),
        ):
            self.assertIn("  - " + menu, painel_txt.splitlines())
            menu_dir = os.path.join(painel_dir, menu + ".pulldown")
            with open(os.path.join(menu_dir, "bundle.yaml"), "r", encoding="utf-8") as fm:
                layout = [linha.strip()[2:] for linha in fm if linha.strip().startswith("- ")]
            self.assertEqual(layout, list(comandos))
            for cmd in comandos:
                self.assertNotIn("  - " + cmd, painel_txt.splitlines())
                self.assertTrue(os.path.isfile(os.path.join(menu_dir, cmd + ".pushbutton", "script.py")))
            for icone in ("icon.png", "icon.dark.png"):
                with open(os.path.join(menu_dir, icone), "rb") as imagem:
                    self.assertEqual(imagem.read(8), b"\x89PNG\r\n\x1a\n")

        # Compatibilidade IronPython 2.7 + XAML + sem marcas externas
        btn_dir = os.path.join(painel_dir, "BibliotecaAutoBIM.pushbutton")
        for ic in ("icon.png", "icon.dark.png"):
            ic_p = os.path.join(btn_dir, ic)
            self.assertTrue(os.path.isfile(ic_p))
            with open(ic_p, "rb") as fi:
                self.assertEqual(fi.read(8), b"\x89PNG\r\n\x1a\n")

        for py_p in (
            os.path.join(btn_dir, "script.py"),
            os.path.join(LIB_DIR, "Snippets", "_biblioteca_autobim.py"),
        ):
            with open(py_p, "rb") as f:
                raw = f.read()
            self.assertFalse(raw.startswith(b"\xef\xbb\xbf"), "BOM em: " + py_p)
            texto = raw.decode("utf-8")
            tree = ast.parse(texto, filename=py_p)
            for node in ast.walk(tree):
                self.assertFalse(isinstance(node, ast.JoinedStr), "f-string em: " + py_p)
            self.assertNotIn("oficina criativa", texto.lower())
            self.assertIsNone(re.search(r"\bOC_", texto))

        xaml = self.bib.XAML_BIBLIOTECA_AUTOBIM
        root = ET.fromstring(xaml.encode("utf-8"))
        proib_tags = set(["StackPanel", "WrapPanel", "Grid", "Border", "ScrollViewer"])
        proib_attrs = set(["FontWeight", "FontSize", "Foreground", "FontFamily"])
        for elem in root.iter():
            t = elem.tag.split("}")[-1]
            if t in proib_tags:
                for attr in elem.attrib:
                    a = attr.split("}")[-1]
                    self.assertNotIn(a, proib_attrs, "Atributo {} proibido em {}".format(a, t))

        for token in ("tb_busca", "pnl_colecoes", "pnl_categorias", "pnl_tipos", "pnl_cards", "sl_zoom", "cb_ordem"):
            self.assertIn(token, xaml)

        with open(os.path.join(LIB_DIR, "Snippets", "_biblioteca_autobim.py"), "r", encoding="utf-8") as f_bib:
            bib_src = f_bib.read()
        self.assertIn('clr.AddReference("System")', bib_src)
        self.assertIn('clr.AddReference("PresentationFramework")', bib_src)
        self.assertIn('clr.AddReference("PresentationCore")', bib_src)
        idx_sys_proc = bib_src.find("from System.Diagnostics import Process as SysProcess")
        idx_has_wpf = bib_src.find("HAS_WPF_BIB = True")
        self.assertGreater(idx_sys_proc, 0)
        self.assertGreater(idx_has_wpf, idx_sys_proc)
        # SysProcess deve ficar em bloco try/except separado antes do bloco HAS_WPF_BIB
        self.assertIn("except Exception:\n    SysProcess = None", bib_src[:idx_has_wpf])

    def test_catalogo_registro_scan_filtros_favorito_e_miniatura(self):
        tmp = tempfile.mkdtemp(prefix="autobim_bib_test_")
        try:
            sub_dir = os.path.join(tmp, "_subfamilias")
            blocos_dir = os.path.join(tmp, "Blocos")
            os.makedirs(sub_dir)
            os.makedirs(blocos_dir)

            rfa_porta = os.path.join(tmp, "AutoBIM_PORTA MADEIRA - Giro - 1 Folha Lisa.rfa")
            rfa_porta_bak = os.path.join(tmp, "AutoBIM_PORTA MADEIRA - Giro - 1 Folha Lisa.0001.rfa")
            rfa_sub = os.path.join(sub_dir, "Sub_Folha.rfa")
            rfa_ducha = os.path.join(blocos_dir, "AutoBIM_DUCHA_Deca.rfa")
            for p in (rfa_porta, rfa_porta_bak, rfa_sub, rfa_ducha):
                with open(p, "wb") as f:
                    f.write(b"RFA_TEST")

            cat_json = os.path.join(tmp, "catalogo_autobim.json")
            self.bib.registrar_familia_catalogo(
                rfa_ducha,
                origem="blocos",
                categoria=u"Peças Hidrossanitárias",
                tipo_produto=u"Automático (pelo nome do arquivo)",
                fabricante=u"Deca",
                modelo=u"Acqua",
                dimensoes=u"124 x 124,2 x 342 mm",
                receita={"arquivo_origem": r"C:\teste\ducha.skp"},
                catalogo_path=cat_json,
            )

            itens = self.bib.escanear_catalogo_familias(pasta_raiz=tmp, catalogo_path=cat_json)
            # Backup .0001.rfa e _subfamilias devem ser ignorados -> 2 familias validas
            self.assertEqual(len(itens), 2)
            ducha_reg = [x for x in itens if "DUCHA" in x.get("nome_arquivo", "")][0]
            self.assertEqual(ducha_reg.get("tipo_produto"), u"CHUVEIRO")

            self.assertTrue(self.bib.alternar_favorito_catalogo(rfa_ducha, catalogo_path=cat_json))
            self.bib.marcar_uso_catalogo(rfa_ducha, catalogo_path=cat_json)

            itens_at = self.bib.escanear_catalogo_familias(pasta_raiz=tmp, catalogo_path=cat_json)
            self.assertEqual(len(self.bib.filtrar_catalogo_familias(itens_at, colecao="blocos")), 1)
            self.assertEqual(len(self.bib.filtrar_catalogo_familias(itens_at, colecao="esquadrias")), 1)
            self.assertEqual(len(self.bib.filtrar_catalogo_familias(itens_at, colecao="favoritas")), 1)
            self.assertEqual(len(self.bib.filtrar_catalogo_familias(itens_at, colecao="recentes")), 1)
            self.assertEqual(len(self.bib.filtrar_catalogo_familias(itens_at, busca=u"deca")), 1)
            self.assertEqual(len(self.bib.filtrar_catalogo_familias(itens_at, categoria=u"Portas")), 1)

            # Miniatura isometrica PNG valida
            partes_cubo = [{
                "nome": "Cubo",
                "vertices": [
                    (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (1.0, 1.0, 0.0), (0.0, 1.0, 0.0),
                    (0.0, 0.0, 1.0), (1.0, 0.0, 1.0), (1.0, 1.0, 1.0), (0.0, 1.0, 1.0),
                ],
                "triangulos": [
                    (0, 1, 2), (0, 2, 3), (4, 5, 6), (4, 6, 7),
                    (0, 1, 5), (0, 5, 4), (1, 2, 6), (1, 6, 5),
                ],
                "rgb": (2, 132, 199),
                "visivel": True,
            }]
            png = self.bib.renderizar_miniatura_bloco_png(partes_cubo, largura_px=160, altura_px=120)
            self.assertTrue(png.startswith(b"\x89PNG\r\n\x1a\n"))
            self.assertGreater(len(png), 150)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_familia_por_nome_e_item_catalogo(self):
        bib = self.bib

        class FakeId(object):
            def __init__(self, v):
                self.IntegerValue = v

        class FakeSym(object):
            def __init__(self, sid, nome, ativo):
                self.Id = FakeId(sid)
                self.Name = nome
                self.IsActive = ativo

        class FakeFam(object):
            def __init__(self, fid, nome, syms):
                self.Id = FakeId(fid)
                self.Name = nome
                self._syms = syms

            def GetFamilySymbolIds(self):
                return [s.Id for s in self._syms]

        syms = [FakeSym(43, u"80x210", True), FakeSym(44, u"70x210", False)]
        fam = FakeFam(42, u"Porta Giro", syms)
        elementos = dict((s.Id, s) for s in syms)

        class FakeDoc(object):
            def GetElement(self, eid):
                return elementos.get(eid)

        class FakeCollector(object):
            def __init__(self, doc):
                pass

            def OfClass(self, cls):
                return [fam, FakeFam(50, u"Outra", [])]

        original_collector = bib.FilteredElementCollector
        original_family = bib.Family
        bib.FilteredElementCollector = FakeCollector
        bib.Family = object
        try:
            achada = bib.familia_por_nome(FakeDoc(), u"Porta Giro")
            self.assertEqual(achada["id"], 42)
            self.assertEqual([t["nome"] for t in achada["tipos"]],
                             [u"70x210", u"80x210"])
            self.assertFalse(achada["tipos"][0]["ativo"])
            # Fallback sem diferenciar maiusculas.
            self.assertEqual(
                bib.familia_por_nome(FakeDoc(), u"porta giro")["id"], 42)
            self.assertIsNone(bib.familia_por_nome(FakeDoc(), u"Inexistente"))
        finally:
            bib.FilteredElementCollector = original_collector
            bib.Family = original_family

        tmp = tempfile.mkdtemp()
        try:
            catalogo = os.path.join(tmp, "catalogo.json")
            caminho = os.path.join(tmp, "porta.rfa")
            bib.salvar_catalogo_json(
                {"versao": 1, "itens": [
                    {"caminho_rfa": caminho, "titulo": u"Porta"}]},
                catalogo_path=catalogo)
            item = bib.item_catalogo_por_caminho(caminho, catalogo_path=catalogo)
            self.assertEqual(item["titulo"], u"Porta")
            self.assertIsNone(bib.item_catalogo_por_caminho(
                os.path.join(tmp, "outra.rfa"), catalogo_path=catalogo))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


    def test_familia_por_nome_com_name_que_levanta(self):
        # Regressao: em alguns tipos (ex.: WallType) .Name levanta
        # AttributeError no IronPython e getattr(..., "Name", u"")
        # mascara a falha; a homonima precisa ser detectada pelo
        # parametro ALL_MODEL_TYPE_NAME mesmo assim.
        bib = self.bib

        class FakeId(object):
            def __init__(self, v):
                self.IntegerValue = v

        class FakeParam(object):
            HasValue = True

            def __init__(self, valor):
                self._valor = valor

            def AsString(self):
                return self._valor

        class FakeBip(object):
            ALL_MODEL_TYPE_NAME = "ALL_MODEL_TYPE_NAME"
            SYMBOL_NAME_PARAM = "SYMBOL_NAME_PARAM"

        class FakeSemName(object):
            def __init__(self, eid, nome):
                self.Id = FakeId(eid)
                self._nome = nome

            @property
            def Name(self):
                raise AttributeError("Name")

            def get_Parameter(self, bip):
                if bip == FakeBip.ALL_MODEL_TYPE_NAME:
                    return FakeParam(self._nome)
                return None

        class FakeSym(FakeSemName):
            IsActive = True

        class FakeFam(FakeSemName):
            def __init__(self, fid, nome, syms):
                FakeSemName.__init__(self, fid, nome)
                self._syms = syms

            def GetFamilySymbolIds(self):
                return [s.Id for s in self._syms]

        sym = FakeSym(43, u"80x210")
        fam = FakeFam(42, u"Porta Giro", [sym])

        class FakeDoc(object):
            def GetElement(self, eid):
                return sym if eid is sym.Id else None

        class FakeCollector(object):
            def __init__(self, doc):
                pass

            def OfClass(self, cls):
                return [fam]

        originais = (bib.FilteredElementCollector, bib.Family,
                     bib.Element, bib.BuiltInParameter)
        bib.FilteredElementCollector = FakeCollector
        bib.Family = object
        bib.Element = None
        bib.BuiltInParameter = FakeBip
        try:
            achada = bib.familia_por_nome(FakeDoc(), u"Porta Giro")
            self.assertIsNotNone(achada)
            self.assertEqual(achada["id"], 42)
            self.assertEqual(achada["nome"], u"Porta Giro")
            self.assertEqual([t["nome"] for t in achada["tipos"]],
                             [u"80x210"])
        finally:
            (bib.FilteredElementCollector, bib.Family,
             bib.Element, bib.BuiltInParameter) = originais


    def test_carregar_familia_homonima_loadfamily_false(self):
        # Regressao (validacao 2a, Revit 2021): LoadFamily devolve
        # False quando a familia ja estava carregada, mesmo recarregando
        # com sobrescrita via IFamilyLoadOptions; o sucesso e o
        # out-param Family preenchido, nao o retorno booleano.
        bib = self.bib

        class FakeId(object):
            def __init__(self, v):
                self.IntegerValue = v

        class FakeSym(object):
            def __init__(self):
                self.Id = FakeId(43)
                self.Name = u"80x210"
                self.IsActive = False

            def Activate(self):
                self.IsActive = True

        sym = FakeSym()

        class FakeFam(object):
            Id = FakeId(42)
            Name = u"Porta Giro"

            def GetFamilySymbolIds(self):
                return [sym.Id]

        fam = FakeFam()
        chamadas = []

        class FakeStrongBox(object):
            def __init__(self):
                self.Value = None

        class FakeDoc(object):
            def GetElement(self, eid):
                return sym if eid is sym.Id else None

            def LoadFamily(self, caminho, opts, fam_ref):
                # OnFamilyFound recebe o out como StrongBox (.Value).
                caixa = FakeStrongBox()
                self.assert_opts = opts.OnFamilyFound(True, caixa)
                chamadas.append(caixa.Value)
                fam_ref.Value = fam
                return False  # ja carregada: recarregou, mas retorna False

        class FakeTransaction(object):
            def __init__(self, doc, nome):
                self.committed = False
                self.rolled_back = False

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def Start(self):
                pass

            def Commit(self):
                self.committed = True

            def RollBack(self):
                self.rolled_back = True

        class FakeRef(object):
            def __init__(self):
                self.Value = None

        class FakeRefFactory(object):
            def __getitem__(self, cls):
                return FakeRef

        class FakeClr(object):
            Reference = FakeRefFactory()

        tmp = tempfile.mkdtemp()
        caminho = os.path.join(tmp, "porta.rfa")
        with open(caminho, "wb") as fh:
            fh.write(b"rfa")
        originais = (bib.Transaction, bib.Family, bib.clr,
                     bib.item_catalogo_por_caminho)
        bib.Transaction = FakeTransaction
        bib.Family = object
        bib.clr = FakeClr()
        bib.item_catalogo_por_caminho = lambda c: None
        try:
            res = bib.carregar_familia_no_documento(FakeDoc(), caminho)
        finally:
            (bib.Transaction, bib.Family, bib.clr,
             bib.item_catalogo_por_caminho) = originais
            shutil.rmtree(tmp, ignore_errors=True)
        self.assertTrue(res["carregada"])
        self.assertTrue(res["recarregada"])
        self.assertEqual(chamadas, [True])  # sobrescrever valores
        self.assertTrue(sym.IsActive)  # simbolo reativado
        self.assertEqual(res["familia"]["nome"], u"Porta Giro")
        self.assertFalse(res["marcou_uso_catalogo"])


    def test_carregar_homonima_out_param_vazio(self):
        # Regressao (validacao 2a, Revit 2021): no reload de homonima
        # LoadFamily pode devolver False E deixar o out-param vazio,
        # mesmo recarregando com sobrescrita. Sucesso = OnFamilyFound
        # chamado aceitando + familia presente no documento depois.
        bib = self.bib

        class FakeId(object):
            def __init__(self, v):
                self.IntegerValue = int(v)

        class FakeSym(object):
            Id = FakeId(43)
            Name = u"80x210"
            IsActive = True

            def Activate(self):
                pass

        sym = FakeSym()

        class FakeFam(object):
            Id = FakeId(42)
            Name = u"porta"

            def GetFamilySymbolIds(self):
                return [sym.Id]

        fam = FakeFam()

        class FakeStrongBox(object):
            def __init__(self):
                self.Value = None

        class FakeDoc(object):
            def GetElement(self, eid):
                if getattr(eid, "IntegerValue", None) == 42:
                    return fam
                return sym

            def LoadFamily(self, caminho, opts, fam_ref):
                caixa = FakeStrongBox()
                assert opts.OnFamilyFound(True, caixa)
                assert caixa.Value is True
                # out-param NAO preenchido, retorno False (reload 2021)
                return False

        class FakeTransaction(object):
            def __init__(self, doc, nome):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def Start(self):
                pass

            def Commit(self):
                pass

            def RollBack(self):
                raise AssertionError("nao deveria reverter reload aceito")

        class FakeRef(object):
            def __init__(self):
                self.Value = None

        class FakeRefFactory(object):
            def __getitem__(self, cls):
                return FakeRef

        class FakeClr(object):
            Reference = FakeRefFactory()

        tmp = tempfile.mkdtemp()
        caminho = os.path.join(tmp, "porta.rfa")
        with open(caminho, "wb") as fh:
            fh.write(b"rfa")
        originais = (bib.Transaction, bib.Family, bib.clr, bib.ElementId,
                     bib.item_catalogo_por_caminho, bib.familia_por_nome,
                     bib._familia_elemento_por_nome)
        bib.Transaction = FakeTransaction
        bib.Family = object
        bib.clr = FakeClr()
        bib.ElementId = FakeId
        bib.item_catalogo_por_caminho = lambda c: None
        bib.familia_por_nome = lambda d, n: {
            "id": 42, "nome": u"porta",
            "tipos": [{"id": 43, "nome": u"80x210", "ativo": True}]}
        bib._familia_elemento_por_nome = lambda d, n: fam
        try:
            res = bib.carregar_familia_no_documento(FakeDoc(), caminho)
        finally:
            (bib.Transaction, bib.Family, bib.clr, bib.ElementId,
             bib.item_catalogo_por_caminho,
             bib.familia_por_nome,
             bib._familia_elemento_por_nome) = originais
            shutil.rmtree(tmp, ignore_errors=True)
        self.assertTrue(res["carregada"])
        self.assertTrue(res["recarregada"])
        self.assertTrue(res["on_family_found"])
        self.assertEqual(res["familia"]["nome"], u"porta")


    def test_carregar_homonima_inalterada_sem_chamada_opcoes(self):
        # Regressao (validacao 2a, Revit 2021): familia ja carregada e
        # .rfa inalterado => LoadFamily devolve False, out-param vazio
        # e OnFamilyFound NUNCA e chamado (comportamento documentado
        # da API). Isso e sucesso "ja presente sem alteracao", nao
        # recusa; sobrescrita so com .rfa alterado.
        bib = self.bib

        class FakeId(object):
            def __init__(self, v):
                self.IntegerValue = int(v)

        class FakeSym(object):
            Id = FakeId(43)
            Name = u"80x210"
            IsActive = True

            def Activate(self):
                pass

        sym = FakeSym()

        class FakeFam(object):
            Id = FakeId(42)
            Name = u"porta"

            def GetFamilySymbolIds(self):
                return [sym.Id]

        fam = FakeFam()

        class FakeDoc(object):
            def GetElement(self, eid):
                if getattr(eid, "IntegerValue", None) == 42:
                    return fam
                return sym

            def LoadFamily(self, caminho, opts, fam_ref):
                # Nao chama opts: familia inalterada.
                return False

        class FakeTransaction(object):
            def __init__(self, doc, nome):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def Start(self):
                pass

            def Commit(self):
                pass

            def RollBack(self):
                raise AssertionError("nao deveria reverter homonima inalterada")

        class FakeRef(object):
            def __init__(self):
                self.Value = None

        class FakeRefFactory(object):
            def __getitem__(self, cls):
                return FakeRef

        class FakeClr(object):
            Reference = FakeRefFactory()

        tmp = tempfile.mkdtemp()
        caminho = os.path.join(tmp, "porta.rfa")
        with open(caminho, "wb") as fh:
            fh.write(b"rfa")
        originais = (bib.Transaction, bib.Family, bib.clr, bib.ElementId,
                     bib.item_catalogo_por_caminho, bib.familia_por_nome,
                     bib._familia_elemento_por_nome)
        bib.Transaction = FakeTransaction
        bib.Family = object
        bib.clr = FakeClr()
        bib.ElementId = FakeId
        bib.item_catalogo_por_caminho = lambda c: None
        bib.familia_por_nome = lambda d, n: {
            "id": 42, "nome": u"porta",
            "tipos": [{"id": 43, "nome": u"80x210", "ativo": True}]}
        bib._familia_elemento_por_nome = lambda d, n: fam
        try:
            res = bib.carregar_familia_no_documento(FakeDoc(), caminho)
        finally:
            (bib.Transaction, bib.Family, bib.clr, bib.ElementId,
             bib.item_catalogo_por_caminho,
             bib.familia_por_nome,
             bib._familia_elemento_por_nome) = originais
            shutil.rmtree(tmp, ignore_errors=True)
        self.assertTrue(res["carregada"])
        self.assertTrue(res["ja_presente"])
        self.assertTrue(res["sem_alteracao"])
        self.assertFalse(res["recarregada"])
        self.assertFalse(res["sobrescreveu_valores"])
        self.assertFalse(res["on_family_found"])



    def _carregar_cenario(self, comportamento):
        # Cenario fake de carregar_familia_no_documento para as
        # combinacoes de retorno/out-param/chamadas do LoadFamily.
        bib = self.bib

        class FakeId(object):
            def __init__(self, v):
                self.Value = int(v)
                self.IntegerValue = int(v)

        class FakeSym(object):
            Id = FakeId(43)
            Name = u"80x210"
            IsActive = True

            def Activate(self):
                pass

        sym = FakeSym()

        class FakeFam(object):
            Id = FakeId(42)
            Name = u"porta"

            def GetFamilySymbolIds(self):
                return [sym.Id]

        fam = FakeFam()

        class FakeStrongBox(object):
            def __init__(self):
                self.Value = None

        class FakeDoc(object):
            def GetElement(self, eid):
                return sym

            def LoadFamily(self, caminho, opts, fam_ref):
                if comportamento == "excecao":
                    raise RuntimeError("falha simulada do Revit")
                if comportamento in ("chamada_out_vazio",):
                    caixa = FakeStrongBox()
                    assert opts.OnFamilyFound(True, caixa)
                    assert caixa.Value is True
                    return False
                if comportamento == "retorno_true_sem_chamada":
                    return True
                # ausente_depois: nao chama opcoes, nao preenche out
                return False

        class FakeTransaction(object):
            def __init__(self, doc, nome):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def Start(self):
                pass

            def Commit(self):
                pass

            def RollBack(self):
                pass

        class FakeRef(object):
            def __init__(self):
                self.Value = None

        class FakeRefFactory(object):
            def __getitem__(self, cls):
                return FakeRef

        class FakeClr(object):
            Reference = FakeRefFactory()

        def element_id_2026(v):
            raise TypeError("ElementId(int) nao aceito no Revit 2026")

        tmp = tempfile.mkdtemp()
        caminho = os.path.join(tmp, "porta.rfa")
        with open(caminho, "wb") as fh:
            fh.write(b"rfa")
        originais = (bib.Transaction, bib.Family, bib.clr, bib.ElementId,
                     bib.item_catalogo_por_caminho, bib.familia_por_nome,
                     bib._familia_elemento_por_nome)
        bib.Transaction = FakeTransaction
        bib.Family = object
        bib.clr = FakeClr()
        bib.ElementId = element_id_2026
        bib.item_catalogo_por_caminho = lambda c: None
        bib.familia_por_nome = lambda d, n: {
            "id": 42, "nome": u"porta",
            "tipos": [{"id": 43, "nome": u"80x210", "ativo": True}]}
        bib._familia_elemento_por_nome = (
            (lambda d, n: None) if comportamento == "ausente_depois"
            else (lambda d, n: fam))
        try:
            return bib.carregar_familia_no_documento(FakeDoc(), caminho)
        finally:
            (bib.Transaction, bib.Family, bib.clr, bib.ElementId,
             bib.item_catalogo_por_caminho,
             bib.familia_por_nome,
             bib._familia_elemento_por_nome) = originais
            shutil.rmtree(tmp, ignore_errors=True)

    def test_carregar_2026_chamada_out_vazio_homonima_presente(self):
        # Regressao (validacao 2a, Revit 2026, executar4): reload da
        # mesma copia modificada com out-param vazio era reportado
        # como recusa porque a busca da homonima reconstruia
        # ElementId(int), que o 2026 nao aceita. Sucesso = homonima
        # presente apos a chamada, com diagnostico completo.
        res = self._carregar_cenario("chamada_out_vazio")
        self.assertTrue(res["carregada"])
        self.assertTrue(res["recarregada"])
        self.assertTrue(res["sobrescreveu_valores"])
        self.assertFalse(res["sem_alteracao"])
        diag = res["diagnostico"]
        self.assertEqual(diag["retorno_loadfamily"], False)
        self.assertFalse(diag["out_param_presente"])
        self.assertEqual(diag["chamadas_opcoes"], ["OnFamilyFound"])
        self.assertEqual(diag["homonima_antes"]["id"], 42)
        self.assertEqual(diag["homonima_depois"]["id"], 42)
        self.assertIsNone(diag["excecao"])

    def test_carregar_retorno_true_sem_chamada_e_sem_alteracao(self):
        res = self._carregar_cenario("retorno_true_sem_chamada")
        self.assertTrue(res["carregada"])
        self.assertTrue(res["sem_alteracao"])
        self.assertFalse(res["recarregada"])
        self.assertFalse(res["sobrescreveu_valores"])
        self.assertEqual(res["diagnostico"]["retorno_loadfamily"], True)
        self.assertEqual(res["diagnostico"]["chamadas_opcoes"], [])

    def test_carregar_recusa_traz_diagnostico(self):
        with self.assertRaises(RuntimeError) as ctx:
            self._carregar_cenario("ausente_depois")
        diag = ctx.exception.diagnostico
        self.assertEqual(diag["retorno_loadfamily"], False)
        self.assertFalse(diag["out_param_presente"])
        self.assertEqual(diag["chamadas_opcoes"], [])
        self.assertEqual(diag["homonima_antes"]["id"], 42)
        self.assertIsNone(diag["homonima_depois"])

    def test_carregar_excecao_traz_diagnostico(self):
        with self.assertRaises(RuntimeError) as ctx:
            self._carregar_cenario("excecao")
        diag = ctx.exception.diagnostico
        self.assertIn("falha simulada", diag["excecao"])
        self.assertIsNone(diag["retorno_loadfamily"])

    def test_carregar_e_resolver_familia_false_mas_presente(self):
        # Lote 1 (menores): geradores que recarregam a familia recem-
        # gerada (blocos, esquadrias, perfis) nao podem tratar o
        # False do LoadFamily como falha quando a familia esta no
        # documento (homonima inalterada, out-param vazio).
        bib = self.bib

        class FakeId(object):
            def __init__(self, v):
                self.Value = v

        class FakeFam(object):
            Id = FakeId(42)
            Name = u"Bloco Teste"

            def GetFamilySymbolIds(self):
                return []

        fam = FakeFam()

        class FakeCollector(object):
            def __init__(self, doc):
                pass

            def OfClass(self, cls):
                return self

            def ToElements(self):
                return [fam]

            def __iter__(self):
                return iter([fam])

        class FakeRef(object):
            Value = None

        class FakeDoc(object):
            def LoadFamily(self, caminho, opts, fam_ref):
                return False  # ja carregada, .rfa inalterado

        class FakeDocAusente(object):
            def LoadFamily(self, caminho, opts, fam_ref):
                return False

        originais = (bib.FilteredElementCollector, bib.Family,
                     bib.Element, bib.BuiltInParameter)
        bib.FilteredElementCollector = FakeCollector
        bib.Family = object
        bib.Element = None
        bib.BuiltInParameter = None
        try:
            achada = bib.carregar_e_resolver_familia(
                FakeDoc(), "Bloco Teste.rfa", None, FakeRef())
            self.assertIs(achada, fam)
            bib.FilteredElementCollector = type(
                "Vazio", (object,), {
                    "__init__": lambda self, doc: None,
                    "OfClass": lambda self, cls: self,
                    "ToElements": lambda self: [],
                    "__iter__": lambda self: iter([]),
                })
            ausente = bib.carregar_e_resolver_familia(
                FakeDocAusente(), "Bloco Teste.rfa", None, FakeRef())
            self.assertIsNone(ausente)
        finally:
            (bib.FilteredElementCollector, bib.Family,
             bib.Element, bib.BuiltInParameter) = originais

    def test_geradores_usam_carregar_e_resolver_familia(self):
        # Fiacao do lote 1: nenhum gerador decide sucesso pelo retorno
        # booleano do LoadFamily; todos resolvem a familia presente.
        for nome in ("_conversor_blocos.py", "_esquadrias_gen.py",
                     "_finishes_ceilings.py"):
            caminho = os.path.join(LIB_DIR, "Snippets", nome)
            with open(caminho, "r", encoding="utf-8") as fh:
                fonte = fh.read()
            self.assertIn("carregar_e_resolver_familia", fonte, nome)
            self.assertNotIn("if doc.LoadFamily", fonte, nome)
            self.assertNotIn("if not ok or fam_ref.Value", fonte, nome)


if __name__ == "__main__":
    unittest.main()
