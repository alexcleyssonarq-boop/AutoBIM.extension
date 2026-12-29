# -*- coding: utf-8 -*-
"""Importação de tipos com padrão de balaústres do projeto auxiliar."""
import os
from Snippets._escadas_perfis import transacao

# Passo em cm no RVT 2021 e número de módulos completos da amostra.
MODULOS = {"metal": (27.5, 6), "vidro": (80., 2)}

CATALOGO = {"metal": "AutoBIM_Vertical_01", "vidro": "AutoBIM_Vidro_01"}


def configurar(plano, chave):
    if chave not in CATALOGO:
        raise ValueError(u"Preenchimento desconhecido.")
    passo, n = MODULOS[chave]
    return dict(plano, preset=chave, alturas=[], travessas=0,
                passo_modulo=passo, modulos=n, comprimento=passo * n)


def selecionar(tipos, chave, nome):
    encontrados = [t for t in tipos if nome(t) == CATALOGO[chave]]
    if len(encontrados) != 1:
        raise ValueError(u"Tipo ausente ou ambíguo no auxiliar: " + CATALOGO[chave])
    return encontrados[0]


def duplicados(db, conflitos):
    if conflitos:
        return db.DuplicateTypeAction.Abort
    return db.DuplicateTypeAction.UseDestinationTypes


def copiar(db, origem, destino, ids):
    conflitos = []

    class Conflitos(db.IDuplicateTypeNamesHandler):
        def OnDuplicateTypeNamesFound(self, args):
            conflitos.extend(args.GetTypeIds())
            return duplicados(db, conflitos)

    opcoes = db.CopyPasteOptions()
    try:
        opcoes.SetDuplicateTypeNamesHandler(Conflitos())
        return db.ElementTransformUtils.CopyElements(origem, ids, destino, db.Transform.Identity, opcoes)
    except Exception:
        if conflitos:
            raise ValueError(u"Importação cancelada. Há tipos com o mesmo nome e definições diferentes.")
        raise
    finally:
        opcoes.Dispose()


def abrir(doc):
    caminho = os.path.join(os.path.dirname(__file__), "GuardaCorpos2021.rvt")
    if not os.path.isfile(caminho):
        raise ValueError(u"Projeto auxiliar não encontrado: " + caminho)
    return doc.Application.OpenDocumentFile(caminho)


def validar_nomes(nomes, chave, nome):
    existentes = set(n.strip().lower() for n in nomes)
    if CATALOGO[chave].lower() in existentes:
        raise ValueError(u"Já existe no projeto o tipo auxiliar " + CATALOGO[chave])
    if not nome.strip() or nome.strip().lower() in existentes.union(n.lower() for n in CATALOGO.values()):
        raise ValueError(u"Informe um nome exclusivo e não reservado pelo catálogo.")


def importar(db, doc, origem, chave, nome):
    from System.Collections.Generic import List
    classe = db.Architecture.RailingType
    ler = db.Element.Name.GetValue
    antes = list(db.FilteredElementCollector(doc).OfClass(classe))
    validar_nomes([ler(t) for t in antes], chave, nome)
    tipos = db.FilteredElementCollector(origem).OfClass(classe)
    alvo = selecionar(tipos, chave, ler)
    ids = List[db.ElementId]()
    ids.Add(alvo.Id)
    copiados = copiar(db, origem, doc, ids)
    filtrados = [doc.GetElement(i) for i in copiados if isinstance(doc.GetElement(i), classe)]
    tipo = selecionar(filtrados, chave, ler)
    if any(t.Id == tipo.Id for t in antes):
        raise ValueError(u"O Revit reutilizou um tipo existente.")
    tipo.Name = nome
    return tipo


def aplicar_preset(db, doc, nome, plano, ids, aplicar):
    origem = abrir(doc)
    try:
        grupo = db.TransactionGroup(doc, u"AutoBIM - Guarda-corpo")
        if grupo.Start() != db.TransactionStatus.Started:
            raise ValueError(u"Não foi possível iniciar a importação.")
        try:
            with transacao(db, doc, u"Importar preenchimento"):
                novo = importar(db, doc, origem, plano["preset"], nome)
            aplicar(db, doc, novo, nome, plano, ids, True)
            if grupo.Assimilate() != db.TransactionStatus.Committed:
                raise ValueError(u"O Revit cancelou a importação do guarda-corpo.")
            return novo
        except Exception:
            if grupo.GetStatus() == db.TransactionStatus.Started:
                grupo.RollBack()
            raise
    finally:
        origem.Close(False)
