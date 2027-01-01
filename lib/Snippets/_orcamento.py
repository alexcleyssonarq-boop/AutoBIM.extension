# -*- coding: utf-8 -*-
"""Medição e orçamento de acabamentos com rastreabilidade."""
import csv
import io
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP


try:
    unicode
except NameError:
    unicode = str

CAMPOS_PRECO = ("categoria", "tipo", "unidade", "codigo", "descricao", "preco_unitario", "fonte")
CAMPOS_SAIDA = (
    "projeto", "fase", "grupo", "categoria", "tipo", "unidade", "ids_elementos", "ids_ambientes",
    "quantidade", "perda_percentual", "quantidade_com_perda", "codigo", "descricao",
    "fonte", "competencia", "uf", "regime", "preco_unitario", "subtotal", "situacao",
)
ROTULOS = {"piso": u"Piso", "forro": u"Forro", "revestimento": u"Revestimento", "rodape": u"Rodapé"}


def numero(texto):
    s = unicode(texto).strip()
    if u"," in s:
        s = s.replace(u".", u"").replace(u",", u".")
    try:
        valor = Decimal(s)
    except InvalidOperation:
        raise ValueError(u"Número inválido: {}".format(texto))
    if not valor.is_finite() or valor < 0:
        raise ValueError(u"Informe um número finito maior ou igual a zero.")
    return valor


def _chave(categoria, tipo, unidade):
    return tuple(unicode(v).strip().lower() for v in (categoria, tipo, unidade))


def ler_precos(caminho):
    """Importa um CSV UTF-8 de composição por categoria, tipo e unidade."""
    with io.open(caminho, "r", encoding="utf-8-sig", newline="") as arquivo:
        texto = arquivo.read()
    linhas = texto.splitlines(True)
    ironpython = isinstance(u"", unicode) and not isinstance(u"", str)
    entrada = [linha.encode("utf8") for linha in linhas] if ironpython else linhas
    leitor = csv.DictReader(entrada, delimiter=";")
    cabecalho = [x.strip().lower() for x in leitor.fieldnames or []]
    if len(cabecalho) != len(set(cabecalho)) or not set(CAMPOS_PRECO).issubset(cabecalho):
        raise ValueError(u"Colunas obrigatórias: " + u";".join(CAMPOS_PRECO))
    leitor.fieldnames = cabecalho
    precos = {}
    for linha in leitor:
        if None in linha or any(linha.get(campo) is None for campo in CAMPOS_PRECO):
            raise ValueError(u"Linha {} incompleta.".format(leitor.line_num))
        dados = {k: (linha[k].decode("utf8") if ironpython else linha[k]).strip() for k in CAMPOS_PRECO}
        chave = _chave(dados["categoria"], dados["tipo"], dados["unidade"])
        if chave in precos:
            raise ValueError(u"Preço duplicado na linha {}.".format(leitor.line_num))
        if not all(chave) or not all(dados[k] for k in ("codigo", "descricao", "fonte")):
            raise ValueError(u"Identificação e fonte obrigatórias na linha {}.".format(leitor.line_num))
        dados["preco_unitario"] = numero(dados["preco_unitario"])
        precos[chave] = dados
    return precos


def consolidar(registros, por_pavimento, perda, precos, precos_sinapi=None):
    """Agrupa medidas sem atribuir a área integral de uma peça a vários ambientes."""
    perda = numero(perda)
    if perda > 100:
        raise ValueError(u"Informe uma perda entre 0 e 100%.")
    por_elemento = {}
    for registro in registros:
        por_elemento.setdefault(registro["elemento"], []).append(registro)
    grupos = {}
    for associados in por_elemento.values():
        ambientes = {item["ambiente_id"] for item in associados}
        categorias = {item["categoria"] for item in associados}
        partilhado = len(ambientes) > 1 or any(item["compartilhado"] for item in associados)
        linhas = associados[:1] if por_pavimento else associados
        for linha in linhas:
            grupo = linha["pavimento"] if por_pavimento else linha["ambiente"]
            estado = u""
            if len(categorias) > 1:
                estado = u"Classificação ambígua"
            elif not por_pavimento and partilhado:
                estado = u"Compartilhado · medir separadamente"
            elif por_pavimento and not grupo:
                estado = u"Sem nível de origem"
            elif linha["quantidade"] is None:
                estado = u"Sem medida disponível"
            chave = (grupo or u"Sem nível", linha["categoria"], linha["tipo"], linha["unidade"], estado, linha.get("tipo_uid", ""))
            item = grupos.setdefault(chave, {"quantidade": Decimal(0), "elementos": set(), "ambientes": set()})
            if linha["elemento"] not in item["elementos"] and not estado:
                item["quantidade"] += linha["quantidade"]
            item["elementos"].add(linha["elemento"])
            item["ambientes"].update(ambientes if por_pavimento else (linha["ambiente_id"],))

    saida = []
    for (grupo, cat, tipo, unidade, estado, uid), item in sorted(grupos.items()):
        preco = (precos_sinapi or {}).get((cat, uid, unidade)) or precos.get(_chave(cat, tipo, unidade), {})
        medida = None if estado else item["quantidade"]
        ajustada = None if medida is None else medida * (1 + perda / 100)
        unitario = preco.get("preco_unitario")
        subtotal = None if ajustada is None or unitario is None else (
            ajustada * unitario).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        saida.append(dict(grupo=grupo, categoria=cat, tipo=tipo, unidade=unidade, tipo_uid=uid,
                          ids_elementos=sorted(item["elementos"]), ids_ambientes=sorted(item["ambientes"]),
                          quantidade=medida, perda_percentual=perda, quantidade_com_perda=ajustada,
                          codigo=preco.get("codigo", u""), descricao=preco.get("descricao", u""),
                          fonte=preco.get("fonte", u""), competencia=preco.get("competencia", u""),
                          uf=preco.get("uf", u""), regime=preco.get("regime", u""),
                          preco_unitario=unitario, subtotal=subtotal,
                          situacao=estado or (u"Orçado" if subtotal is not None else preco.get("situacao", u"Sem preço"))))
    return saida


def decimal_br(valor, casas=3):
    if valor is None:
        return u""
    # Sem format spec com precisao: o Decimal do IronPython 2.7 levanta
    # "Precision not allowed in integer format specifier".
    if not isinstance(valor, Decimal):
        valor = Decimal(unicode(valor))
    quantizado = valor.quantize(Decimal(1).scaleb(-casas), rounding=ROUND_HALF_UP)
    return format(quantizado, "f").replace(u".", u",")


def _celula(valor):
    if valor is None:
        texto = u""
    elif isinstance(valor, Decimal):
        texto = format(valor, "f").replace(u".", u",")
    elif isinstance(valor, list):
        texto = u", ".join(unicode(v) for v in valor)
    else:
        texto = unicode(valor)
        if texto.lstrip().startswith((u"=", u"+", u"-", u"@")) or texto.startswith((u"\t", u"\r", u"\n")):
            texto = u"'" + texto
    return u'"' + texto.replace(u'"', u'""') + u'"'


def exportar_csv(caminho, linhas, projeto=u"", fase=u""):
    with io.open(caminho, "w", encoding="utf-8-sig", newline="") as arquivo:
        arquivo.write(u";".join(CAMPOS_SAIDA) + u"\r\n")
        for linha in linhas:
            linha = dict(linha, projeto=projeto, fase=fase)
            arquivo.write(u";".join(_celula(linha[campo]) for campo in CAMPOS_SAIDA) + u"\r\n")



def coletar(doc, fase_id):
    """Coleta acabamentos detectados em ambientes delimitados da fase escolhida."""
    from Autodesk.Revit.DB import BuiltInCategory, BuiltInParameter, FilteredElementCollector
    from Snippets import _clonar_acabamentos as clonar
    from Snippets import _diagnostico_modelo as diagnostico

    rooms = []
    for room in FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_Rooms).WhereElementIsNotElementType():
        fase = room.get_Parameter(BuiltInParameter.ROOM_PHASE)
        if room.Area > 1e-4 and fase is not None and fase.AsElementId() == fase_id:
            rooms.append(room)
    cache = clonar.construir_cache_documento(doc) if rooms else None
    if cache:
        for chave, candidatos in cache.items():
            validos = []
            for item in candidatos:
                elemento = item.get("el")
                if elemento is None:
                    elemento = doc.GetElement(diagnostico._revit_id(item["id"]))
                try:
                    if elemento is not None and unicode(elemento.GetPhaseStatus(fase_id)) in (u"Existing", u"New"):
                        validos.append(item)
                except Exception:
                    continue
            cache[chave] = validos
    registros, avisos = [], []
    unidade_por_cat = {"piso": "m2", "forro": "m2", "revestimento": "m2", "rodape": "m"}
    for room in rooms:
        info = clonar.inspecionar_ambiente_revit(doc, room, cache)
        rid = diagnostico._eid_int(room.Id)
        ambiente = u"{} · ID {}".format(info["nome"], rid)
        if not info["valido"]:
            avisos.append(u"{} · sem contorno válido".format(ambiente))
            continue
        if not info["detectados"]:
            avisos.append(u"{} · sem acabamento detectado".format(ambiente))
        for mensagem in info.get("diagnostico") or []:
            avisos.append(u"{} · {}".format(ambiente, mensagem))
        for categoria, detectado in info["detectados"].items():
            atual = info["existentes"][categoria]
            for eid in atual["element_ids"]:
                el = doc.GetElement(diagnostico._revit_id(eid))
                if el is None or unicode(el.GetPhaseStatus(fase_id)) not in (u"Existing", u"New"):
                    avisos.append(u"{} · ID {} fora da fase ou indisponível".format(ambiente, eid))
                    continue
                nivel = doc.GetElement(el.LevelId)
                if nivel is None and categoria in ("revestimento", "rodape"):
                    base = el.get_Parameter(BuiltInParameter.WALL_BASE_CONSTRAINT)
                    nivel = doc.GetElement(base.AsElementId()) if base is not None else None
                medida = None
                if categoria == "rodape":
                    curva = getattr(el.Location, "Curve", None)
                    if curva is not None and curva.Length > 0:
                        medida = Decimal(unicode(curva.Length)) * Decimal("0.3048")
                else:
                    area = el.get_Parameter(BuiltInParameter.HOST_AREA_COMPUTED)
                    if area is not None and area.HasValue and area.AsDouble() > 0:
                        medida = Decimal(unicode(area.AsDouble())) * Decimal("0.09290304")
                tipo = detectado.get("tipo_nome") or u"Sem tipo identificado"
                familia = detectado.get("familia_nome")
                if familia:
                    tipo = u"{} :: {}".format(familia, tipo)
                tipo_revit = doc.GetElement(el.GetTypeId())
                registros.append(dict(elemento=eid, ambiente=ambiente, ambiente_id=rid,
                                      tipo_uid=tipo_revit.UniqueId if tipo_revit is not None else "",
                                      pavimento=u"{} · ID {}".format(nivel.Name, diagnostico._eid_int(nivel.Id)) if nivel else u"",
                                      categoria=categoria, tipo=tipo, unidade=unidade_por_cat[categoria],
                                      quantidade=medida, compartilhado=atual.get("compartilhado", False)))
    return registros, avisos
