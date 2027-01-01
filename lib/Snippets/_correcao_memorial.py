# -*- coding: utf-8 -*-
"""Planeja uma correção de acabamento por ambiente e categoria."""
import math

from Snippets import _receita_ambiente as ra

try:
    unicode
except NameError:
    unicode = str


def acao_disponivel(categoria, inspecao, divergente):
    if not inspecao.get("valido"):
        return None
    atual = inspecao.get("existentes", {}).get(categoria, {})
    if not atual.get("existe"):
        avisos = u" ".join(inspecao.get("diagnostico") or [])
        if (categoria == "revestimento" and u"(Paint)" in avisos
                or categoria == "rodape" and u"(WallSweep)" in avisos):
            return None
        return ra.ACAO_CRIAR
    if (divergente and categoria in ("piso", "forro") and not atual.get("compartilhado")
            and len(atual.get("element_ids") or []) == 1):
        return ra.ACAO_SUBSTITUIR
    return None


def _confirmar_alvo(doc, room, elemento, categoria):
    import clr
    from Autodesk.Revit.DB import (BuiltInCategory, FilteredElementCollector, HostObjectUtils,
                                   IntersectionResultArray, Line, XYZ)

    local = room.Location
    caixa = elemento.get_BoundingBox(None)
    if local is None or caixa is None:
        raise ValueError(u"Não foi possível verificar a geometria do acabamento.")
    obter = HostObjectUtils.GetTopFaces if categoria == "piso" else HostObjectUtils.GetBottomFaces
    faces = [elemento.GetGeometryObjectFromReference(ref) for ref in obter(elemento)]

    def cobre(ponto):
        linha = Line.CreateBound(XYZ(ponto.X, ponto.Y, caixa.Min.Z - 1),
                                XYZ(ponto.X, ponto.Y, caixa.Max.Z + 1))
        for face in faces:
            intersecoes = clr.Reference[IntersectionResultArray]()
            face.Intersect(linha, intersecoes)
            if intersecoes.Value is not None and intersecoes.Value.Size > 0:
                return True
        return False

    if not cobre(local.Point):
        raise ValueError(u"O acabamento não cobre o ponto de referência do ambiente.")
    for outro in FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_Rooms).WhereElementIsNotElementType():
        if (outro.Id != room.Id and outro.LevelId == room.LevelId and outro.Area > 1e-4
                and outro.Location is not None and cobre(outro.Location.Point)):
            raise ValueError(u"O acabamento também cobre o ponto de referência de outro ambiente.")


def _trocar_tipo(doc, elemento, tipo):
    from Autodesk.Revit.DB import ElementId, Transaction, TransactionStatus
    if elemento.Pinned or elemento.GroupId != ElementId.InvalidElementId:
        raise ValueError(u"O elemento está fixado ou faz parte de um grupo.")
    if elemento.GetTypeId() == tipo.Id or not elemento.IsValidType(tipo.Id):
        raise ValueError(u"O tipo escolhido deve ser diferente e compatível com o elemento.")
    with Transaction(doc, u"AutoBIM Check — Trocar tipo de acabamento") as tx:
        if tx.Start() != TransactionStatus.Started:
            raise RuntimeError(u"O Revit não iniciou a troca de tipo.")
        novo_id = elemento.ChangeTypeId(tipo.Id)
        if novo_id != ElementId.InvalidElementId:
            tx.RollBack()
            raise RuntimeError(u"O tipo escolhido exige recriar o elemento. A operação foi desfeita.")
        if tx.Commit() != TransactionStatus.Committed:
            raise RuntimeError(u"O Revit não confirmou a troca de tipo.")


def _medida(forms, rotulo, padrao, positiva=True):
    texto = forms.ask_for_string(default=unicode(padrao), prompt=rotulo, title=u"Corrigir acabamento")
    if texto is None:
        return None
    try:
        numero = float(texto.strip().replace(u",", u"."))
        if math.isnan(numero) or math.isinf(numero) or (positiva and numero <= 0):
            raise ValueError()
        return numero
    except (ValueError, OverflowError):
        raise ValueError(u"Informe uma medida numérica válida.")


def corrigir(doc, room, categoria, inspecao, previsto, divergente):
    """Mostra o alvo e o tipo e só aplica após confirmação explícita."""
    from pyrevit import forms
    from Snippets import _clonar_acabamentos as clonar
    from Snippets import _diagnostico_modelo as diagnostico

    acao = acao_disponivel(categoria, inspecao, divergente)
    if acao is None:
        return False
    from Autodesk.Revit.DB import BuiltInParameter
    if room.DesignOption is not None:
        raise ValueError(u"A correção guiada está disponível para o modelo principal.")
    fase = room.get_Parameter(BuiltInParameter.ROOM_PHASE)
    fase_vista = doc.ActiveView.get_Parameter(BuiltInParameter.VIEW_PHASE) if doc.ActiveView else None
    if fase is None or fase_vista is None or fase.AsElementId() != fase_vista.AsElementId():
        raise ValueError(u"Abra uma vista da mesma fase do ambiente para corrigir o acabamento.")
    receita = ra.normalizar_receita({categoria: previsto})
    cfg = receita[categoria]
    cfg["ativo"] = True
    mapas = clonar._coletar_mapas_tipos(doc)
    if categoria == "rodape":
        cfg["modo"] = "parede"
    mapa = mapas[{"piso": "floor_types", "forro": "ceiling_types",
                  "revestimento": "wall_types", "rodape": "wall_types"}[categoria]]
    elemento = None
    if acao == ra.ACAO_SUBSTITUIR:
        eid = inspecao["existentes"][categoria]["element_ids"][0]
        elemento = doc.GetElement(diagnostico._revit_id(eid))
        if elemento is None:
            raise ValueError(u"O elemento detectado não está mais disponível.")
        if unicode(elemento.GetPhaseStatus(fase.AsElementId())) not in (u"Existing", u"New"):
            raise ValueError(u"O acabamento não está ativo na fase do ambiente.")
        if elemento.DesignOption is not None:
            raise ValueError(u"O acabamento pertence a uma opção de projeto.")
        _confirmar_alvo(doc, room, elemento, categoria)
        opcoes = [nome for nome, tipo in mapa.items()
                  if tipo.Id != elemento.GetTypeId() and elemento.IsValidType(tipo.Id)]
    else:
        opcoes = clonar._tipos_disponiveis_para_planejador(mapas, receita)[categoria]
    if not opcoes:
        raise ValueError(u"Nenhum tipo disponível para esta operação nesta versão do Revit.")
    tipo_nome = forms.SelectFromList.show(sorted(opcoes), title=u"Escolher tipo para {}".format(
        ra.ROTULOS_CATEGORIA[categoria]), button_name=u"Preparar prévia")
    if not tipo_nome:
        return False
    cfg["tipo_nome"] = tipo_nome
    detalhe = (u"Trocar o tipo no elemento ID {}. Tipo atual: {}.".format(
        eid, inspecao["existentes"][categoria]["tipo_nome"]) if elemento is not None else u"Criar acabamento.")
    if acao == ra.ACAO_CRIAR:
        campo, rotulo = {
            "piso": ("offset_cm", u"Deslocamento do piso em relação ao ambiente (cm)"),
            "forro": ("altura_m", u"Altura do forro a partir do piso do ambiente (m)"),
            "revestimento": ("altura_m", u"Altura do revestimento no perímetro do ambiente (m)"),
            "rodape": ("altura_cm", u"Altura do rodapé do tipo parede no perímetro (cm)"),
        }[categoria]
        medida = _medida(forms, rotulo, cfg[campo], positiva=categoria != "piso")
        if medida is None:
            return False
        cfg[campo] = medida
        detalhe += u"\n{}: {}.".format(rotulo, medida)
        if categoria in ("revestimento", "rodape"):
            cfg["unir_hospedeira"] = False
            detalhe += u"\nA criação segue todo o contorno externo do ambiente."
        plano = ra.planejar_aplicacao_receita(
            receita, [categoria], [inspecao],
            tipos_disponiveis=clonar._tipos_disponiveis_para_planejador(mapas, receita))
        if not plano["resumo"][ra.ACAO_CRIAR]:
            raise ValueError(plano["itens"][0]["acoes"][categoria]["motivo"])
    mensagem = u"Ambiente: {} · ID {}\nAcabamento: {}\nTipo escolhido: {}\n{}\n\nAplicar esta correção?".format(
        inspecao["nome"], inspecao["room_id"], ra.ROTULOS_CATEGORIA[categoria], tipo_nome, detalhe)
    if not forms.alert(mensagem, title=u"Confirmar correção do memorial", yes=True, no=True, ok=False):
        return False
    if elemento is not None:
        _trocar_tipo(doc, elemento, mapa[tipo_nome])
    else:
        resultado = clonar.aplicar_plano_clonagem(doc, receita, plano, {inspecao["room_id"]: room})
        if not resultado["ambientes_ok"]:
            raise RuntimeError(u"\n".join(resultado["erros"]) or u"O acabamento não foi criado.")
    return True
