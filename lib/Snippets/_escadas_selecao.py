# -*- coding: utf-8 -*-
u"""Prévia e aplicação de um novo tipo às instâncias selecionadas."""
from Snippets import _escadas_api as api
from Snippets import _escadas_presets as presets
from Snippets._escadas_perfis import transacao


def inspecionar(db, doc, ids):
    alvos, ignorados = [], 0
    for ident in ids:
        elemento = doc.GetElement(ident)
        if isinstance(elemento, db.Architecture.Railing):
            tipo = doc.GetElement(elemento.GetTypeId())
            nome = tipo.get_Parameter(db.BuiltInParameter.SYMBOL_NAME_PARAM) if tipo else None
            alvos.append((ident, (nome.AsString() if nome else None) or u"Tipo indisponível"))
        else:
            ignorados += 1
    return alvos, ignorados


def aplicar(db, doc, base, nome, plano, materiais, ids):
    alvos, ignorados = inspecionar(db, doc, ids)
    if not alvos or ignorados:
        raise ValueError(u"Revise os guarda-corpos selecionados antes de aplicar.")

    grupo = db.TransactionGroup(doc, u"AutoBIM - Aplicar guarda-corpo à seleção")
    try:
        if grupo.Start() != db.TransactionStatus.Started:
            raise ValueError(u"Não foi possível iniciar a aplicação.")
        if "preset" in plano:
            tipo = presets.aplicar_preset(db, doc, nome, plano, materiais, api.aplicar)
        else:
            tipo = api.aplicar(db, doc, base, nome, plano, materiais)[0]
        with transacao(db, doc, u"Trocar tipo dos guarda-corpos selecionados"):
            for ident, _ in alvos:
                elemento = doc.GetElement(ident)
                if not isinstance(elemento, db.Architecture.Railing) or not elemento.IsValidType(tipo.Id):
                    raise ValueError(u"Guarda-corpo {} incompatível com o novo tipo.".format(ident))
                if elemento.ChangeTypeId(tipo.Id) != db.ElementId.InvalidElementId:
                    raise ValueError(u"O Revit tentou substituir o guarda-corpo {}.".format(ident))
            doc.Regenerate()
            for ident, _ in alvos:
                elemento = doc.GetElement(ident)
                if elemento is None or elemento.GetTypeId() != tipo.Id:
                    raise ValueError(u"O Revit não aplicou o tipo ao guarda-corpo {}.".format(ident))
        if grupo.Assimilate() != db.TransactionStatus.Committed:
            raise ValueError(u"O Revit cancelou a aplicação à seleção.")
    except Exception:
        if grupo.GetStatus() == db.TransactionStatus.Started:
            grupo.RollBack()
        raise
    finally:
        grupo.Dispose()
    return len(alvos)
