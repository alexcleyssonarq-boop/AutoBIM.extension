# -*- coding: utf-8 -*-
"""Correcao guiada de acabamento por ambiente e categoria (conferencia de memorial).

Motor sem UI: ``planejar_correcao`` (somente leitura) e
``executar_correcao`` sao usados pela janela do AutoBIM Check e pela acao
MCP ``correcao_memorial``. ``corrigir`` e apenas a coleta de parametros da
UI (escolha de tipo/medida e confirmacao) sobre o mesmo motor.
"""
import math

from Snippets import _receita_ambiente as ra

try:
    unicode
except NameError:
    unicode = str

# Medida pedida ao criar cada categoria: campo da receita, rotulo, positiva.
MEDIDAS_CRIACAO = {
    "piso": ("offset_cm", u"Deslocamento do piso em relação ao ambiente (cm)", False),
    "forro": ("altura_m", u"Altura do forro a partir do piso do ambiente (m)", True),
    "revestimento": ("altura_m", u"Altura do revestimento no perímetro do ambiente (m)", True),
    "rodape": ("altura_cm", u"Altura do rodapé do tipo parede no perímetro (cm)", True),
}

_MAPA_TIPOS = {"piso": "floor_types", "forro": "ceiling_types",
               "revestimento": "wall_types", "rodape": "wall_types"}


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


def motivo_bloqueio(categoria, inspecao, divergente):
    """Explica por que nenhuma correcao esta disponivel (acao_disponivel None)."""
    if not inspecao.get("valido"):
        return u"Inspeção do ambiente indisponível ou ambiente inválido."
    atual = inspecao.get("existentes", {}).get(categoria, {})
    if not atual.get("existe"):
        avisos = u" ".join(inspecao.get("diagnostico") or [])
        if categoria == "revestimento" and u"(Paint)" in avisos:
            return u"Revestimento detectado como pintura (Paint); criação bloqueada."
        if categoria == "rodape" and u"(WallSweep)" in avisos:
            return u"Rodapé detectado como varredura de parede (WallSweep); criação bloqueada."
        return u"Acabamento ausente sem ação de criação disponível."
    if categoria not in ("piso", "forro"):
        return u"Troca de tipo guiada só existe para piso e forro; o acabamento já existe."
    if not divergente:
        return u"Sem divergência de identificação com o memorial; nada a corrigir."
    if atual.get("compartilhado"):
        return u"Acabamento compartilhado com outro ambiente; troca de tipo bloqueada."
    if len(atual.get("element_ids") or []) != 1:
        return u"Acabamento com múltiplos elementos; troca de tipo bloqueada."
    return u"Nenhuma correção disponível para este alvo."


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


def _eid_int(eid):
    if eid is None:
        return None
    eid = getattr(eid, "Id", eid)
    for attr in ("Value", "IntegerValue"):
        if hasattr(eid, attr):
            try:
                return int(getattr(eid, attr))
            except Exception:
                pass
    try:
        return int(eid)
    except Exception:
        return None


def _validar_medida(categoria, valor):
    campo, rotulo, positiva = MEDIDAS_CRIACAO[categoria]
    try:
        numero = float(unicode(valor).strip().replace(u",", u"."))
    except (ValueError, OverflowError, AttributeError):
        raise ValueError(u"Informe uma medida numérica válida para {0}.".format(rotulo))
    if math.isnan(numero) or math.isinf(numero) or (positiva and numero <= 0):
        raise ValueError(u"Informe uma medida numérica válida para {0}.".format(rotulo))
    return numero


def _fase_ambiente(doc, room, exigir_fase_vista):
    """ID da fase do ambiente; a UI exige vista na mesma fase, o MCP nao.

    Decisao: no caminho MCP nao ha vista ativa confiavel, entao vale a fase
    do proprio ambiente (ROOM_PHASE) e o estado do elemento nessa fase.
    """
    try:
        from Autodesk.Revit.DB import BuiltInParameter
    except Exception:
        return None
    fase = room.get_Parameter(BuiltInParameter.ROOM_PHASE)
    if exigir_fase_vista:
        vista = getattr(doc, "ActiveView", None)
        fase_vista = vista.get_Parameter(BuiltInParameter.VIEW_PHASE) if vista else None
        if fase is None or fase_vista is None or fase.AsElementId() != fase_vista.AsElementId():
            raise ValueError(u"Abra uma vista da mesma fase do ambiente para corrigir o acabamento.")
    if fase is None:
        return None
    return fase.AsElementId()


def planejar_correcao(doc, room, categoria, inspecao, previsto, divergente,
                      tipo_nome=None, medida=None, exigir_fase_vista=False,
                      clonar=None, diagnostico=None, confirmar_alvo=None):
    """Planeja a correcao sem tocar no modelo e sem UI.

    Devolve plano com ``acao`` (criar/substituir/bloqueado), ``motivo``,
    ``opcoes_tipos``, tipo/medida escolhidos, avisos e referencias internas
    (chaves com ``_``) para ``executar_correcao``. Bloqueios de negocio
    (sem divergencia, Paint/WallSweep, compartilhado, multiplo, fixado/
    agrupado, sem tipos, tipo indisponivel/incompativel) viram plano
    bloqueado; erros de contexto (design option, fase, geometria do alvo,
    medida invalida) levantam ValueError.
    """
    if categoria not in ra.CATEGORIAS:
        raise ValueError(u"Categoria inválida: {0}. Use {1}.".format(
            unicode(categoria), u", ".join(ra.CATEGORIAS)))
    if clonar is None:
        from Snippets import _clonar_acabamentos as clonar
    if diagnostico is None:
        from Snippets import _diagnostico_modelo as diagnostico

    receita = ra.normalizar_receita({categoria: previsto if isinstance(previsto, dict) else {}})
    cfg = receita[categoria]
    cfg["ativo"] = True
    if categoria == "rodape":
        cfg["modo"] = "parede"
    atual = (inspecao.get("existentes") or {}).get(categoria) or {}
    plano = {
        "acao": ra.ACAO_BLOQUEADO,
        "motivo": u"",
        "categoria": categoria,
        "rotulo_categoria": ra.ROTULOS_CATEGORIA[categoria],
        "room_id": inspecao.get("room_id"),
        "nome": inspecao.get("nome") or u"",
        "divergente": bool(divergente),
        "tipo_nome": unicode(tipo_nome).strip() if tipo_nome else u"",
        "tipo_atual": atual.get("tipo_nome") or u"",
        "existentes_ids": list(atual.get("element_ids") or []),
        "compartilhado": bool(atual.get("compartilhado")),
        "fixado": False,
        "agrupado": False,
        "opcoes_tipos": [],
        "medida_campo": None,
        "medida_rotulo": u"",
        "medida": None,
        "avisos": [],
        "previsto": dict(cfg),
        "_receita": receita,
        "_inspecao": inspecao,
        "_elemento": None,
        "_tipo": None,
        "_plano_clonagem": None,
    }

    acao = acao_disponivel(categoria, inspecao, divergente)
    if acao is None:
        plano["motivo"] = motivo_bloqueio(categoria, inspecao, divergente)
        return plano

    if getattr(room, "DesignOption", None) is not None:
        raise ValueError(u"A correção guiada está disponível para o modelo principal.")
    fase_id = _fase_ambiente(doc, room, exigir_fase_vista)
    mapas = clonar._coletar_mapas_tipos(doc)
    mapa = mapas[_MAPA_TIPOS[categoria]]
    elemento = None
    if acao == ra.ACAO_SUBSTITUIR:
        eid = atual["element_ids"][0]
        elemento = doc.GetElement(diagnostico._revit_id(eid))
        if elemento is None:
            raise ValueError(u"O elemento detectado não está mais disponível.")
        plano["_elemento"] = elemento
        plano["fixado"] = bool(getattr(elemento, "Pinned", False))
        grupo = getattr(elemento, "GroupId", None)
        plano["agrupado"] = bool(grupo is not None and _eid_int(grupo) not in (None, -1))
        if fase_id is not None:
            try:
                estado_fase = unicode(elemento.GetPhaseStatus(fase_id))
            except Exception:
                estado_fase = u"Existing"
            if estado_fase not in (u"Existing", u"New"):
                raise ValueError(u"O acabamento não está ativo na fase do ambiente.")
        if getattr(elemento, "DesignOption", None) is not None:
            raise ValueError(u"O acabamento pertence a uma opção de projeto.")
        (confirmar_alvo or _confirmar_alvo)(doc, room, elemento, categoria)
        opcoes = [nome for nome, tipo in mapa.items()
                  if tipo.Id != elemento.GetTypeId() and elemento.IsValidType(tipo.Id)]
        plano["avisos"].append(u"A troca preserva o ID do elemento; se o tipo exigir recriar, a operação é desfeita.")
        if plano["fixado"] or plano["agrupado"]:
            plano["motivo"] = u"O elemento está fixado ou faz parte de um grupo."
            plano["opcoes_tipos"] = sorted(opcoes)
            return plano
    else:
        opcoes = list(clonar._tipos_disponiveis_para_planejador(mapas, receita)[categoria])
        campo, rotulo, _positiva = MEDIDAS_CRIACAO[categoria]
        plano["medida_campo"] = campo
        plano["medida_rotulo"] = rotulo
        valor = cfg[campo] if medida is None else _validar_medida(categoria, medida)
        plano["medida"] = float(valor)
        cfg[campo] = float(valor)
        if categoria in ("revestimento", "rodape"):
            cfg["unir_hospedeira"] = False
            plano["avisos"].append(u"A criação segue todo o contorno externo do ambiente.")
    plano["opcoes_tipos"] = sorted(opcoes)
    plano["previsto"] = dict(cfg)
    if not opcoes:
        plano["motivo"] = u"Nenhum tipo disponível para esta operação nesta versão do Revit."
        return plano
    if plano["tipo_nome"] and plano["tipo_nome"] not in opcoes:
        plano["motivo"] = u"Tipo '{0}' não disponível ou incompatível para {1} neste projeto.".format(
            plano["tipo_nome"], ra.ROTULOS_CATEGORIA[categoria])
        return plano
    plano["acao"] = acao
    if plano["tipo_nome"]:
        cfg["tipo_nome"] = plano["tipo_nome"]
        plano["previsto"] = dict(cfg)
        plano["_tipo"] = mapa.get(plano["tipo_nome"])
        if acao == ra.ACAO_CRIAR:
            plano_clonagem = ra.planejar_aplicacao_receita(
                receita, [categoria], [inspecao],
                tipos_disponiveis=clonar._tipos_disponiveis_para_planejador(mapas, receita))
            plano["_plano_clonagem"] = plano_clonagem
            if not plano_clonagem["resumo"][ra.ACAO_CRIAR]:
                plano["acao"] = ra.ACAO_BLOQUEADO
                plano["motivo"] = plano_clonagem["itens"][0]["acoes"][categoria]["motivo"]
    return plano


def executar_correcao(doc, room, plano, clonar=None, trocar_tipo=None):
    """Executa um plano de ``planejar_correcao`` ja confirmado."""
    if plano.get("acao") == ra.ACAO_BLOQUEADO:
        raise ValueError(plano.get("motivo") or u"Correção bloqueada.")
    if not plano.get("tipo_nome"):
        raise ValueError(u"Escolha o tipo do acabamento antes de executar a correção.")
    if clonar is None:
        from Snippets import _clonar_acabamentos as clonar
    categoria = plano["categoria"]
    if plano["acao"] == ra.ACAO_SUBSTITUIR:
        elemento = plano.get("_elemento")
        tipo = plano.get("_tipo")
        if elemento is None or tipo is None:
            raise ValueError(u"Plano de troca de tipo incompleto; gere uma nova prévia.")
        (trocar_tipo or _trocar_tipo)(doc, elemento, tipo)
        eid = _eid_int(elemento)
        return {"aplicados": 1, "erros": [], "acao": plano["acao"], "categoria": categoria,
                "elemento_id": eid, "ids": [eid], "tipo_nome": plano["tipo_nome"]}
    resultado = clonar.aplicar_plano_clonagem(
        doc, plano["_receita"], plano["_plano_clonagem"],
        {plano["_inspecao"]["room_id"]: room})
    if not resultado.get("ambientes_ok"):
        raise RuntimeError(u"\n".join(resultado.get("erros") or [])
                           or u"O acabamento não foi criado.")
    criados = dict(resultado.get("criados") or {})
    return {"aplicados": sum(int(v or 0) for v in criados.values()),
            "erros": list(resultado.get("erros") or []), "acao": plano["acao"],
            "categoria": categoria, "criados": criados, "ids": [],
            "tipo_nome": plano["tipo_nome"]}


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
    """UI da correcao guiada: coleta tipo/medida, confirma e aplica o motor."""
    from pyrevit import forms

    plano = planejar_correcao(doc, room, categoria, inspecao, previsto, divergente,
                              exigir_fase_vista=True)
    if plano["acao"] == ra.ACAO_BLOQUEADO:
        if not plano["opcoes_tipos"] and plano["motivo"].startswith(u"Nenhum tipo"):
            raise ValueError(plano["motivo"])
        return False
    tipo_nome = forms.SelectFromList.show(
        plano["opcoes_tipos"], title=u"Escolher tipo para {}".format(
            ra.ROTULOS_CATEGORIA[categoria]), button_name=u"Preparar prévia")
    if not tipo_nome:
        return False
    medida = None
    if plano["acao"] == ra.ACAO_CRIAR:
        campo, rotulo, positiva = MEDIDAS_CRIACAO[categoria]
        medida = _medida(forms, rotulo, plano["previsto"][campo], positiva=positiva)
        if medida is None:
            return False
    plano = planejar_correcao(doc, room, categoria, inspecao, previsto, divergente,
                              tipo_nome=tipo_nome, medida=medida,
                              exigir_fase_vista=True)
    if plano["acao"] == ra.ACAO_BLOQUEADO:
        raise ValueError(plano["motivo"])
    if plano["acao"] == ra.ACAO_SUBSTITUIR:
        detalhe = u"Trocar o tipo no elemento ID {}. Tipo atual: {}.".format(
            plano["existentes_ids"][0], plano["tipo_atual"])
    else:
        detalhe = u"Criar acabamento.\n{}: {}.".format(plano["medida_rotulo"], plano["medida"])
        if categoria in ("revestimento", "rodape"):
            detalhe += u"\nA criação segue todo o contorno externo do ambiente."
    mensagem = u"Ambiente: {} · ID {}\nAcabamento: {}\nTipo escolhido: {}\n{}\n\nAplicar esta correção?".format(
        inspecao["nome"], inspecao["room_id"], ra.ROTULOS_CATEGORIA[categoria], tipo_nome, detalhe)
    if not forms.alert(mensagem, title=u"Confirmar correção do memorial", yes=True, no=True, ok=False):
        return False
    executar_correcao(doc, room, plano)
    return True
