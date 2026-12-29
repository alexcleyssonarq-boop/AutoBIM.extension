# -*- coding: utf-8 -*-
"""Importação de tipos com padrão de balaústres do projeto auxiliar."""
import os

CATALOGO = {"metal": "AutoBIM_Vertical_01", "vidro": "AutoBIM_Vidro_01"}


def configurar(plano, chave):
    if chave not in CATALOGO:
        raise ValueError(u"Preenchimento desconhecido.")
    return dict(plano, preset=chave, alturas=[], travessas=0)


def selecionar(tipos, chave, nome):
    encontrados = [t for t in tipos if nome(t) == CATALOGO[chave]]
    if len(encontrados) != 1:
        raise ValueError(u"Tipo ausente ou ambíguo no auxiliar: " + CATALOGO[chave])
    return encontrados[0]


def duplicados(db, conflitos):
    return db.DuplicateTypeAction.UseDestinationTypes


def copiar(db, origem, destino, ids):
    class Conflitos(db.IDuplicateTypeNamesHandler):
        def OnDuplicateTypeNamesFound(self, args):
            return duplicados(db, list(args.GetTypeIds()))

    opcoes = db.CopyPasteOptions()
    try:
        opcoes.SetDuplicateTypeNamesHandler(Conflitos())
        return db.ElementTransformUtils.CopyElements(origem, ids, destino, db.Transform.Identity, opcoes)
    finally:
        opcoes.Dispose()


def abrir(doc):
    caminho = os.path.join(os.path.dirname(__file__), "GuardaCorpos2021.rvt")
    if not os.path.isfile(caminho):
        raise ValueError(u"Projeto auxiliar não encontrado: " + caminho)
    return doc.Application.OpenDocumentFile(caminho)


def importar(db, doc, origem, chave, nome):
    from System.Collections.Generic import List
    classe = db.Architecture.RailingType
    ler = db.Element.Name.GetValue
    tipos = db.FilteredElementCollector(origem).OfClass(classe)
    alvo = selecionar(tipos, chave, ler)
    ids = List[db.ElementId]()
    ids.Add(alvo.Id)
    copiados = copiar(db, origem, doc, ids)
    filtrados = [doc.GetElement(i) for i in copiados if isinstance(doc.GetElement(i), classe)]
    tipo = selecionar(filtrados, chave, ler)
    tipo.Name = nome
    return tipo
