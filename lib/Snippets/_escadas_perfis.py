# -*- coding: utf-8 -*-
"""Perfis por versão, com contorno único e verificação do uso no projeto."""
import hashlib
import math
import os
import string
from contextlib import contextmanager

CM = 1.0 / 30.48


@contextmanager
def transacao(db, doc, titulo):
    tr = db.Transaction(doc, titulo)
    if tr.Start() != db.TransactionStatus.Started:
        raise ValueError(u"Não foi possível iniciar a transação.")
    try:
        yield
        status = tr.Commit()
    except Exception:
        if tr.GetStatus() == db.TransactionStatus.Started:
            tr.RollBack()
        raise
    if status != db.TransactionStatus.Committed:
        raise ValueError(u"O Revit cancelou a transação de {}.".format(titulo))


def _template(app, uso):
    nomes = {
        "StairNosing": (u"Perfil métrico-Frontal de escada.rft", "Metric Profile-Stair Nosing.rft"),
        "Railing": (u"Perfil métrico-Corrimão.rft", "Metric Profile-Rail.rft"),
    }.get(uso, ()) + (u"Perfil métrico.rft", "Metric Profile.rft")
    pastas = [app.FamilyTemplatePath]
    for letra in string.ascii_uppercase[2:]:
        raiz = os.path.join(letra + ":\\", "ProgramData", "Autodesk", "RVT " + app.VersionNumber, "Family Templates")
        pastas.extend(os.path.join(raiz, idioma) for idioma in ("Portuguese", "English"))
    for pasta in pastas:
        if pasta:
            for nome in nomes:
                caminho = os.path.join(pasta, nome)
                if os.path.isfile(caminho):
                    return caminho
    raise ValueError(u"Instale o modelo Perfil métrico.rft do Revit {}.".format(app.VersionNumber))


def _desenhar(db, doc, perfil, tolerancia):
    vista = next((v for v in db.FilteredElementCollector(doc).OfClass(db.ViewPlan) if not v.IsTemplate), None)
    if vista is None:
        raise ValueError(u"O modelo de perfil precisa de uma planta de referência.")
    uso = int(getattr(db.ProfileFamilyUsage, perfil["uso"]))
    parametro = doc.OwnerFamily.get_Parameter(db.BuiltInParameter.FAM_PROFILE_USAGE)
    if parametro and not parametro.IsReadOnly and parametro.AsInteger() != uso:
        parametro.Set(uso)
    if perfil["raio"]:
        r = perfil["raio"] * CM
        centro = db.XYZ(0., -r, 0.)
        curvas = [db.Arc.Create(centro, r, a, a + math.pi, db.XYZ.BasisX, db.XYZ.BasisY)
                  for a in (0., math.pi)]
    else:
        pts = [db.XYZ(x * CM, y * CM, 0.) for x, y in perfil["pontos"]]
        curvas = []
        for a, b in zip(pts, pts[1:] + pts[:1]):
            if a.DistanceTo(b) <= tolerancia:
                raise ValueError(u"Segmento do perfil abaixo da tolerância do Revit.")
            curvas.append(db.Line.CreateBound(a, b))
    for curva in curvas:
        doc.FamilyCreate.NewDetailCurve(vista, curva)


def gerar(db, app, plano, pasta=None):
    if not pasta:
        pasta = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
                             "generated_families", "Perfis")
    pasta = os.path.join(pasta, app.VersionNumber)
    if not os.path.isdir(pasta):
        os.makedirs(pasta)
    arquivos = {}
    for chave, perfil in plano["perfis"].items():
        dados = ",".join("%.10g,%.10g" % pt for pt in perfil["pontos"])
        assinatura = hashlib.sha256(dados.encode("ascii")).hexdigest()[:16]
        nome = "AutoBIM_{}_{}".format(chave, assinatura)
        if chave == "barra":
            nome += "_{}_{:.8g}_{:.8g}".format("R" if plano["retangular"] else "C",
                                               plano["diametro"], plano["altura_secao"])
        caminho = os.path.join(pasta, nome + ".rfa")
        if not os.path.isfile(caminho):
            familia = app.NewFamilyDocument(_template(app, perfil["uso"]))
            if not familia:
                raise ValueError(u"Falha ao criar o perfil de {}.".format(chave))
            try:
                with transacao(db, familia, u"Perfil " + chave):
                    _desenhar(db, familia, perfil, app.ShortCurveTolerance)
                familia.SaveAs(caminho)
            finally:
                familia.Close(False)
        arquivos[chave] = caminho
    return arquivos


def _simbolo(db, doc, nome):
    for familia in db.FilteredElementCollector(doc).OfClass(db.Family):
        if familia.Name == nome and familia.FamilyCategory and (
                familia.FamilyCategory.Id == db.ElementId(db.BuiltInCategory.OST_ProfileFamilies)):
            return next(iter(familia.GetFamilySymbolIds()), None)


def carregar(db, doc, plano, arquivos):
    ids = {}
    for chave, caminho in arquivos.items():
        nome = os.path.splitext(os.path.basename(caminho))[0]
        simbolo = _simbolo(db, doc, nome)
        if simbolo is None:
            doc.LoadFamily(caminho)
            doc.Regenerate()
            simbolo = _simbolo(db, doc, nome)
        uso = getattr(db.ProfileFamilyUsage, plano["perfis"][chave]["uso"])
        if simbolo is None or simbolo not in db.FamilyUtils.GetProfileSymbols(doc, uso, True):
            raise ValueError(u"Perfil incompatível com {}. Confira {}.".format(chave, caminho))
        ids[chave] = simbolo
    return ids
