# -*- coding: utf-8 -*-
"""Regras de projeto e auditoria de parâmetros e tags do AutoBIM Check."""
import json

from Snippets import _diagnostico_modelo as diagnostico

try:
    unicode
except NameError:
    unicode = str

CATEGORIAS = (
    ("portas", u"Portas", "OST_Doors", "OST_DoorTags"),
    ("janelas", u"Janelas", "OST_Windows", "OST_WindowTags"),
    ("ambientes", u"Ambientes", "OST_Rooms", "OST_RoomTags"),
)
GUID = "785fc391-b35f-4135-85eb-75898a29055b"


def padrao():
    return {"portas": [u"@marca"], "janelas": [u"@marca"], "ambientes": [], "tags": True}


def nomes_parametros(texto):
    nomes = []
    for nome in texto.split(u";"):
        nome = nome.strip()
        if nome and nome not in nomes:
            nomes.append(nome)
    return nomes


def escopo_vistas(disponiveis, selecionadas, em_pranchas, incluir_pranchas):
    ids = set(selecionadas)
    if incluir_pranchas:
        ids.update(em_pranchas)
    return [vista for vista in disponiveis if diagnostico._eid_int(vista.Id) in ids]


def _schema(criar=False):
    from Autodesk.Revit.DB.ExtensibleStorage import AccessLevel, Schema, SchemaBuilder
    from System import Guid, String
    guid = Guid(GUID)
    schema = Schema.Lookup(guid)
    if schema is None and criar:
        builder = SchemaBuilder(guid)
        builder.SetSchemaName("AutoBIMCheck")
        builder.SetReadAccessLevel(AccessLevel.Public)
        builder.SetWriteAccessLevel(AccessLevel.Public)
        builder.AddSimpleField("Criterios", String)
        schema = builder.Finish()
    return schema


def carregar(doc):
    from System import String
    schema = _schema()
    if schema is not None:
        entidade = doc.ProjectInformation.GetEntity(schema)
        if entidade.IsValid():
            return json.loads(unicode(entidade.Get[String](schema.GetField("Criterios"))))
    return padrao()


def salvar(doc, criterios):
    from Autodesk.Revit.DB import Transaction, TransactionStatus
    from Autodesk.Revit.DB.ExtensibleStorage import Entity
    from System import String
    schema = _schema(criar=True)
    entidade = Entity(schema)
    entidade.Set[String](schema.GetField("Criterios"), json.dumps(criterios, ensure_ascii=False))
    with Transaction(doc, u"AutoBIM Check — Salvar critérios") as tx:
        if tx.Start() != TransactionStatus.Started:
            raise RuntimeError(u"Não foi possível iniciar a gravação dos critérios.")
        doc.ProjectInformation.SetEntity(entidade)
        if tx.Commit() != TransactionStatus.Committed:
            raise RuntimeError(u"O Revit não gravou os critérios.")


def vistas_disponiveis(doc):
    from Autodesk.Revit.DB import FilteredElementCollector, View, Viewport
    tipos = {"FloorPlan", "CeilingPlan", "EngineeringPlan", "AreaPlan", "Section", "Elevation", "Detail"}
    vistas = [v for v in FilteredElementCollector(doc).OfClass(View)
              if not v.IsTemplate and unicode(v.ViewType) in tipos
              and FilteredElementCollector.IsViewValidForElementIteration(doc, v.Id)]
    pranchas = {diagnostico._eid_int(vp.ViewId) for vp in FilteredElementCollector(doc).OfClass(Viewport)}
    return sorted(vistas, key=lambda v: unicode(v.Name).lower()), pranchas


def _coletar(doc, categoria, vista=None):
    from Autodesk.Revit.DB import BuiltInCategory, FilteredElementCollector
    coletor = FilteredElementCollector(doc, vista.Id) if vista is not None else FilteredElementCollector(doc)
    return coletor.OfCategory(getattr(BuiltInCategory, categoria)).WhereElementIsNotElementType()


def _parametro_id(ele, nome):
    from Autodesk.Revit.DB import BuiltInParameter
    if nome.lower() == u"@marca":
        return [ele.get_Parameter(BuiltInParameter.ALL_MODEL_MARK)]
    return list(ele.GetParameters(nome))


def problema_parametro(parametros):
    reais = [p for p in parametros if p is not None]
    if not reais:
        return u"parâmetro indisponível"
    if len(reais) > 1:
        return u"mais de um parâmetro com esse nome"
    p = reais[0]
    if not p.HasValue:
        return u"valor em branco"
    tipo = unicode(p.StorageType)
    if tipo == "String" and not (p.AsString() or u"").strip():
        return u"valor em branco"
    if tipo == "ElementId" and diagnostico._eid_int(p.AsElementId()) == -1:
        return u"referência vazia"
    return None


def _ids_tags(doc, tag_categoria, vista, ambiente):
    ids = set()
    for tag in _coletar(doc, tag_categoria, vista):
        if getattr(tag, "IsOrphaned", False):
            continue
        if ambiente:
            marcados = [tag.TaggedLocalRoomId]
        elif hasattr(tag, "GetTaggedLocalElementIds"):
            marcados = tag.GetTaggedLocalElementIds()
        else:
            marcados = [tag.TaggedLocalElementId]
        ids.update(diagnostico._eid_int(eid) for eid in marcados)
    return ids


def _elementos(doc, categoria, vista=None):
    for ele in _coletar(doc, categoria, vista):
        if categoria == "OST_Rooms" and ele.Area <= 1e-4:
            continue
        yield ele


def auditar(doc, criterios, vistas):
    resultados = []
    for chave, rotulo, categoria, tag_categoria in CATEGORIAS:
        parametros = criterios.get(chave, [])
        if parametros:
            for ele in _elementos(doc, categoria):
                falhas = []
                for nome in parametros:
                    motivo = problema_parametro(_parametro_id(ele, nome))
                    if motivo:
                        falhas.append(u"{} ({})".format(u"Marca" if nome.lower() == u"@marca" else nome, motivo))
                if falhas:
                    resultados.append((diagnostico._eid_int(ele.Id), rotulo, u", ".join(falhas)))
        if criterios.get("tags"):
            for vista in vistas:
                marcados = _ids_tags(doc, tag_categoria, vista, chave == "ambientes")
                for ele in _elementos(doc, categoria, vista):
                    eid = diagnostico._eid_int(ele.Id)
                    if eid not in marcados:
                        resultados.append((eid, rotulo, u"Possível falta de tag na vista {}".format(vista.Name)))
    return resultados
