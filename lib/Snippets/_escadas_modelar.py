# -*- coding: utf-8 -*-
"""Eixos locais em cm e inserção no referencial da planta do Revit."""
import math
from Snippets import _escadas as motor
from Snippets._escadas_perfis import CM, transacao


def dimensionar(dados, tipo):
    op = dict(dados)
    # Remova resíduos da conversão de pés antes de comparar as faixas em cm.
    op["desnivel"] = round(motor.numero(op.get("desnivel", 300)), 8)
    limite = round(tipo.MaxRiserHeight / CM, 8)
    minimo = round(tipo.MinTreadDepth / CM, 8)
    if limite <= 0:
        raise ValueError(u"Altura máxima do espelho inválida.")
    if op.get("n") is None:
        piso = None if op.get("piso") is None else motor.numero(op["piso"])
        op["n"] = motor.sugerir_espelhos(op["desnivel"], piso, limite, minimo)
    if op.get("piso") is None:
        op["piso"] = max(minimo, motor.escada(**op)["piso"])
    plano = motor.escada(**op)
    if (plano["espelho"] > limite + 1.e-6 or plano["piso"] < minimo - 1.e-6
            or plano["largura"] < tipo.MinRunWidth / CM - 1.e-6):
        raise ValueError(u"Limites do tipo em cm: espelho ≤ {:.2f}, piso ≥ {:.2f}, largura ≥ {:.2f}.".format(
            limite, minimo, tipo.MinRunWidth / CM))
    return dict(plano, limite_espelho=limite, minimo_piso=minimo)


def planejar(dados, forma, giro):
    if forma not in ("Reta", "L", "U") or giro not in (-1, 1):
        raise ValueError(u"Layout ou giro inválido.")
    n, piso, largura = dados["n"], dados["piso"], dados["largura"]
    primeiro = n if forma == "Reta" else (n + 1) // 2
    x = (primeiro - 1) * piso
    lances = [((0., 0.), (x, 0.), primeiro)]
    patamar = None
    if primeiro != n:
        segundo = n - primeiro
        if segundo < 2:
            raise ValueError(u"Cada lance precisa de pelo menos dois espelhos.")
        meio = largura / 2.
        extensao = (segundo - 1) * piso
        if forma == "L":
            inicio = (x + meio, giro * meio)
            fim = (x + meio, giro * (meio + extensao))
            lateral = meio
        else:
            distancia = largura + 10.
            inicio = (x, giro * distancia)
            fim = (x - extensao, giro * distancia)
            lateral = distancia + meio
        lances.append((inicio, fim, segundo))
        patamar = (x, x + largura, -giro * meio, giro * lateral)
    plano = dict(dados, lances=lances, layout=forma, giro=giro, plataforma=patamar)
    if primeiro < n:
        plano["avisos"] = [a for a in dados["avisos"] if not a.startswith(u"Prever patamares")]
        if primeiro * dados["espelho"] > 320:
            plano["avisos"].append(u"Lance acima de 3,20 m de desnível.")
    return plano


def eixo(a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    norma = math.hypot(dx, dy)
    if norma < 1.e-6:
        raise ValueError(u"Indique dois pontos distintos.")
    return dx / norma, dy / norma


def _construir(db, doc, escada, tipo, plano, origem, direcao):
    arq = db.Architecture
    ux, uy = direcao
    escada.ChangeTypeId(tipo.Id)
    doc.Regenerate()
    escada.DesiredRisersNumber = plano["n"]
    escada.ActualTreadDepth = plano["piso"] * CM
    doc.Regenerate()
    lances = []
    z = escada.BaseElevation

    def ponto(x, y):
        return db.XYZ(origem[0] + CM * (x * ux - y * uy), origem[1] + CM * (x * uy + y * ux), z)

    for inicio, fim, quantidade in plano["lances"]:
        linha = db.Line.CreateBound(ponto(*inicio), ponto(*fim))
        lance = arq.StairsRun.CreateStraightRun(doc, escada.Id, linha, arq.StairsRunJustification.Center)
        lance.ActualRunWidth = plano["largura"] * CM
        doc.Regenerate()
        if lance.ActualRisersNumber != quantidade:
            raise ValueError(u"O tipo alterou a quantidade de espelhos do lance.")
        lances.append(lance)
        z = escada.BaseElevation + lance.TopElevation
    if len(lances) == 2:
        a, b = lances
        if not arq.StairsLanding.CanCreateAutomaticLanding(doc, a.Id, b.Id):
            raise ValueError(u"O Revit não conseguiu unir os lances com patamar.")
        arq.StairsLanding.CreateAutomaticLanding(doc, a.Id, b.Id)
        doc.Regenerate()
        if not list(escada.GetStairsLandings()):
            raise ValueError(u"Patamar ausente.")
    if escada.ActualRisersNumber != plano["n"]:
        raise ValueError(u"Total de espelhos divergente.")


def criar(db, doc, tipo, base, topo, plano, origem, segundo):
    direcao = eixo(origem, segundo)
    escopo = db.StairsEditScope(doc, u"AutoBIM - Escada entre níveis")
    try:
        identificador = escopo.Start(base.Id, topo.Id)
        with transacao(db, doc, u"Lances e patamar"):
            _construir(db, doc, doc.GetElement(identificador), tipo, plano, origem, direcao)

        class Falhas(db.IFailuresPreprocessor):
            def PreprocessFailures(self, acessor):
                for falha in acessor.GetFailureMessages():
                    if falha.GetSeverity() != db.FailureSeverity.Warning:
                        return db.FailureProcessingResult.ProceedWithRollBack
                return db.FailureProcessingResult.Continue

        escopo.Commit(Falhas())
        if doc.GetElement(identificador) is None:
            raise ValueError(u"O Revit reverteu a escada.")
        return identificador
    except Exception:
        if escopo.IsActive:
            escopo.Cancel()
        raise
    finally:
        escopo.Dispose()
