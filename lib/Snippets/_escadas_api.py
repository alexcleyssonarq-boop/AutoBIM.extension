# -*- coding: utf-8 -*-
"""Aplicação transacional dos tipos de circulação vertical no documento."""
from Snippets import _escadas_perfis as perfis
from Snippets._escadas_perfis import CM


def dimensoes(doc, tipo, modo):
    """Lê somente dimensões disponíveis. O desnível pertence à simulação."""
    if modo == "escada":
        lance = doc.GetElement(tipo.RunType)
        patamar = doc.GetElement(tipo.LandingType)
        valores = dict(largura=tipo.MinRunWidth / CM, piso=tipo.MinTreadDepth / CM)
        if lance.HasTreads:
            valores.update(esp_piso=lance.TreadThickness / CM, nariz=lance.NosingLength / CM)
        if lance.HasRisers:
            valores["esp_espelho"] = lance.RiserThickness / CM
        if patamar.IsMonolithic:
            valores["patamar"] = patamar.Thickness / CM
        return valores
    valores = dict(travessas=tipo.RailStructure.GetNonContinuousRailCount())
    if doc.GetElement(tipo.TopRailType):
        valores["topo"] = tipo.TopRailHeight / CM
    alto = doc.GetElement(tipo.PrimaryHandrailType)
    baixo = doc.GetElement(tipo.SecondaryHandrailType)
    if baixo:
        valores["baixo"] = baixo.Height / CM
    if alto:
        valores.update(alto=alto.Height / CM, folga=alto.HandClearance / CM,
                       inicio=alto.StartOrBottomExtensionLength / CM, fim=alto.EndOrTopExtensionLength / CM)
        simbolo = doc.GetElement(alto.ProfileId)
        if simbolo and simbolo.Family.Name.startswith("AutoBIM_barra_"):
            partes = simbolo.Family.Name.split("_")
            if len(partes) == 6 and partes[3] in ("R", "C"):
                valores.update(retangular=partes[3] == "R", diametro=partes[4], altura_secao=partes[5])
    return valores


def _material(db, tipo, chave, material):
    if material is None:
        return
    param = tipo.get_Parameter(getattr(db.BuiltInParameter, chave))
    if not param or param.IsReadOnly or not param.Set(material):
        raise ValueError(u"Material indisponível neste tipo ({0}).".format(chave))


def _escada(db, doc, tipo, nome, p, ids, materiais):
    lance = doc.GetElement(tipo.RunType).Duplicate(nome + u" - Lance")
    patamar = doc.GetElement(tipo.LandingType).Duplicate(nome + u" - Patamar")
    lance.HasTreads = True
    lance.HasRisers = True
    lance.IsSlanted = False
    lance.TreadThickness = p["esp_piso"] * CM
    lance.RiserThickness = p["esp_espelho"] * CM
    lance.TreadProfile = ids["piso"]
    lance.RiserProfile = ids["espelho"]
    lance.NosingProfile = ids["nariz"] if p["nariz"] else db.ElementId.InvalidElementId
    lance.NosingLength = p["nariz"] * CM
    _material(db, lance, "STAIRS_TRISERTYPE_TREAD_MATERIAL", materiais.get("piso"))
    _material(db, lance, "STAIRS_TRISERTYPE_RISER_MATERIAL", materiais.get("espelho"))
    if patamar.IsMonolithic:
        patamar.Thickness = p["patamar"] * CM
        _material(db, patamar, "STAIRS_LANDINGTYPE_LANDING_MATERIAL", materiais.get("patamar"))
    tipo.RunType = lance.Id
    tipo.LandingType = patamar.Id
    tipo.MinRunWidth = p["largura"] * CM
    tipo.MinTreadDepth = p["piso"] * CM
    tipo.MaxRiserHeight = p["espelho"] * CM
    return tipo, lance, patamar


def _continuo(db, doc, origem, classe, nome, perfil, material):
    base = doc.GetElement(origem)
    if base is None:
        base = next(iter(db.FilteredElementCollector(doc).OfClass(classe)), None)
    if base is None:
        raise ValueError(u"Carregue um tipo de {} no projeto.".format(classe.__name__))
    novo = base.Duplicate(nome)
    novo.ProfileId = perfil
    _material(db, novo, "CONTINUOUSRAIL_MATERIALS_PARAM", material)
    return novo


def _guarda(db, doc, tipo, nome, p, ids, materiais):
    arq = db.Architecture
    estrutura = tipo.RailStructure
    anteriores = [estrutura.GetNonContinuousRail(i).MaterialId
                  for i in range(estrutura.GetNonContinuousRailCount())]
    for i in reversed(range(len(anteriores))):
        estrutura.RemoveNonContinuousRail(i)
    perfil = ids["barra"]
    topo = _continuo(db, doc, tipo.TopRailType, arq.TopRailType, nome + u" - Topo",
                     perfil, materiais.get("barra"))
    ativo = tipo.get_Parameter(db.BuiltInParameter.RAILING_SYSTEM_HAS_TOP_RAIL)
    if ativo and not ativo.AsInteger() and (ativo.IsReadOnly or not ativo.Set(1)):
        raise ValueError(u"Escolha uma base com trilho superior habilitado.")
    tipo.TopRailType = topo.Id
    tipo.TopRailHeight = p["topo"] * CM
    barras = []
    for chave, atributo, posicao in (("alto", "PrimaryHandrailType", "PrimaryHandRailPosition"),
                                     ("baixo", "SecondaryHandrailType", "SecondaryHandRailPosition")):
        barra = _continuo(db, doc, getattr(tipo, atributo), arq.HandRailType,
                          nome + u" - Corrimão " + chave, perfil, materiais.get("barra"))
        barra.Height = p[chave] * CM
        barra.HandClearance = p["folga"] * CM
        for extremo, comprimento in (("StartOrBottom", p["inicio"]), ("EndOrTop", p["fim"])):
            estilo = arq.RailExtensionStyle.Post if comprimento else getattr(arq.RailExtensionStyle, "None")
            setattr(barra, extremo + "ExtensionStyle", estilo)
            setattr(barra, extremo + "ExtensionLength", comprimento * CM)
        extra = barra.get_Parameter(db.BuiltInParameter.CONTINUOUSRAIL_PLUS_TREAD_DEPTH_PARAM)
        if extra and extra.AsInteger() and (extra.IsReadOnly or not extra.Set(0)):
            raise ValueError(u"Não foi possível remover o acréscimo de um piso na extensão.")
        setattr(tipo, atributo, barra.Id)
        setattr(tipo, posicao, arq.HandRailPosition.LeftAndRight)
        barras.append(barra)
    if p["alturas"] and not estrutura.IsValidNonContinuousRailProfile(perfil):
        raise ValueError(u"Perfil de travessa inválido.")
    for i, altura in enumerate(p["alturas"]):
        info = estrutura.AddNonContinuousRail(u"Travessa {}".format(i + 1), altura * CM, 0.)
        info.ProfileId = perfil
        if materiais.get("barra") is not None:
            info.MaterialId = materiais["barra"]
        elif i < len(anteriores):
            info.MaterialId = anteriores[i]
    return (tipo, topo) + tuple(barras)


def aplicar(db, doc, base, nome, plano, materiais, editar=False):
    if not nome.strip():
        raise ValueError(u"Informe o nome do tipo.")
    arquivos = perfis.gerar(db, doc.Application, plano)
    with perfis.transacao(db, doc, u"AutoBIM - Tipos de circulação"):
        tipo = base if editar else base.Duplicate(nome.strip())
        if editar:
            from uuid import uuid4
            nome = nome + u" - " + uuid4().hex[:8]
        ids = perfis.carregar(db, doc, plano, arquivos)
        configurar = _escada if plano["modo"] == "escada" else _guarda
        resultado = configurar(db, doc, tipo, nome, plano, ids, materiais)
        doc.Regenerate()
    return resultado
