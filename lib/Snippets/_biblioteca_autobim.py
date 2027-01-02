# -*- coding: utf-8 -*-
"""Biblioteca AutoBIM - Catalogo unificado de familias criadas pelo Conversor de Blocos e Gerador de Esquadrias."""

import codecs
import json
import math
import os
import re
import struct
import time
import unicodedata
import zlib

from Snippets._ui_theme import XAML_OPCAO_C, aplicar_cabecalho

try:
    unicode
except NameError:
    unicode = str

try:
    import clr
except Exception:
    clr = None

try:
    if clr is not None:
        clr.AddReference("System")
        clr.AddReference("System.Drawing")
except Exception:
    pass

try:
    from System.Diagnostics import Process as SysProcess
except Exception:
    SysProcess = None

try:
    if clr is not None:
        clr.AddReference("PresentationCore")
        clr.AddReference("PresentationFramework")
        clr.AddReference("WindowsBase")
    from System import Array, Byte
    from System.IO import MemoryStream
    from System.Windows.Media.Imaging import BitmapImage, BitmapCacheOption
    from System.Windows.Media import Color as WpfColor, SolidColorBrush, Stretch as WpfStretch
    from System.Windows import (
        Visibility as WpfVisibility,
        Thickness as WpfThickness,
        CornerRadius as WpfCornerRadius,
        HorizontalAlignment as WpfHAlign,
        VerticalAlignment as WpfVAlign,
        TextWrapping as WpfTextWrap,
        TextTrimming as WpfTextTrimming,
        FontWeights as WpfFontWeights,
    )
    from System.Windows.Controls import (
        Border as WpfBorder,
        Button as WpfButton,
        Grid as WpfGrid,
        Image as WpfImage,
        StackPanel as WpfStackPanel,
        TextBlock as WpfTextBlock,
        ColumnDefinition as WpfColumnDefinition,
    )
    from System.Windows.Input import Cursors as WpfCursors
    HAS_WPF_BIB = True
except Exception:
    Array = None
    Byte = None
    MemoryStream = None
    BitmapImage = None
    BitmapCacheOption = None
    WpfColor = None
    SolidColorBrush = None
    WpfStretch = None
    WpfVisibility = None
    WpfThickness = None
    WpfCornerRadius = None
    WpfHAlign = None
    WpfVAlign = None
    WpfTextWrap = None
    WpfTextTrimming = None
    WpfFontWeights = None
    WpfBorder = None
    WpfButton = None
    WpfGrid = None
    WpfImage = None
    WpfStackPanel = None
    WpfTextBlock = None
    WpfColumnDefinition = None
    WpfCursors = None
    HAS_WPF_BIB = False

try:
    from Autodesk.Revit.DB import (
        BuiltInParameter,
        Element,
        ElementId,
        Family,
        FamilySource,
        FilteredElementCollector,
        IFamilyLoadOptions,
        Transaction,
    )
    from pyrevit import forms
except Exception:
    Transaction = None
    BuiltInParameter = None
    Element = None
    ElementId = None
    Family = None
    FamilySource = None
    FilteredElementCollector = None
    IFamilyLoadOptions = None
    forms = None


doc = None
uidoc = None

EXT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
GENERATED_DIR = os.path.join(EXT_ROOT, "generated_families")
CATALOGO_PATH = os.path.join(GENERATED_DIR, "catalogo_autobim.json")
THUMBS_DIR = os.path.join(GENERATED_DIR, ".thumbs")
PASTAS_IGNORADAS_SCAN = set(["_subfamilias", ".thumbs", "texturas"])

SUPABASE_CATALOG_URL = (
    u"https://xnnaqrkaelipxiiekilm.supabase.co/rest/v1/familias_catalogo"
    u"?select=id,titulo,nome_arquivo,origem,categoria,tipo_produto,dimensoes,"
    u"versao,revit_min,sha256,tamanho_bytes,url_rfa,url_thumb,changelog,publicado,receita"
    u"&publicado=eq.true&order=atualizado_em.desc"
)
SUPABASE_PUBLISHABLE_KEY = u"sb_publishable_qPyCOARBgR1_ZhGjei_qlA_id6_5Gm0"
ONLINE_DOWNLOAD_DIR = os.path.join(GENERATED_DIR, "Online")


def obter_config_catalogo_online():
    """Retorna (url, headers, permitir_local) respeitando override AUTOBIM_CATALOG_URL."""
    override = os.environ.get("AUTOBIM_CATALOG_URL", u"").strip()
    if override:
        return (unicode(override), {}, True)
    return (SUPABASE_CATALOG_URL, {"apikey": str(SUPABASE_PUBLISHABLE_KEY)}, False)


def _obter_versao_revit_atual():
    try:
        app = getattr(__revit__, "Application", None)
        if app is not None:
            return int(getattr(app, "VersionNumber", 0) or 0) or None
    except Exception:
        pass
    return None


def _badge_status_online(status, item_remoto=None):
    ver = unicode((item_remoto or {}).get("versao") or u"")
    if status == u"novo":
        return (u"NOVO", (2, 132, 199), (240, 249, 255), (186, 230, 253))
    if status == u"atualizado":
        return (u"ATUALIZADO", (21, 128, 61), (240, 253, 244), (187, 247, 208))
    if status == u"desatualizado":
        return (u"ATUALIZAR v%s" % ver if ver else u"ATUALIZAR", (180, 83, 9), (255, 251, 235), (253, 230, 138))
    if status == u"conflito_local":
        return (u"CONFLITO", (185, 28, 28), (254, 242, 242), (254, 202, 202))
    if status == u"incompativel_revit":
        rv_min = (item_remoto or {}).get("revit_min", 2022)
        return (u"REVIT %s+" % rv_min, (100, 116, 139), (241, 245, 249), (203, 213, 225))
    return (u"ONLINE", (51, 65, 85), (241, 245, 249), (203, 213, 225))


def _init_ctx():
    global doc, uidoc
    uidoc = __revit__.ActiveUIDocument
    doc = uidoc.Document


def _norm_ascii(texto):
    txt = unicode(texto or u"")
    dec = unicodedata.normalize("NFKD", txt)
    return u"".join([c for c in dec if not unicodedata.combining(c)]).lower()


def _chave_caminho(caminho):
    return os.path.normcase(os.path.abspath(unicode(caminho or u"")))


def eh_backup_revit_rfa(nome_arquivo):
    """Retorna True se o nome corresponder a backup automatico do Revit (.0001.rfa)."""
    return bool(re.search(r"\.\d{4}\.rfa$", unicode(nome_arquivo or u"").lower()))


def inferir_metadados_rfa(caminho_rfa, pasta_raiz=GENERATED_DIR):
    """Infere origem, categoria, tipo de produto e titulo a partir do nome/caminho do .rfa."""
    base = os.path.splitext(os.path.basename(unicode(caminho_rfa)))[0]
    low = _norm_ascii(base)
    caminho_low = _norm_ascii(caminho_rfa)

    origem = "blocos"
    categoria = u"Mobiliário"
    tipo_produto = u"BLOCO 3D"

    if low.startswith("autobim_porta") or low.startswith("porta"):
        origem = "esquadrias"
        categoria = u"Portas"
        tipo_produto = u"PORTA"
    elif low.startswith("autobim_janela") or low.startswith("janela"):
        origem = "esquadrias"
        categoria = u"Janelas"
        tipo_produto = u"JANELA"
    elif low.startswith("autobim_nicho") or u"nicho" in low:
        origem = "nichos"
        categoria = u"Nichos"
        tipo_produto = u"NICHO"
    else:
        regras = [
            ((u"chuveir", u"ducha"), u"Peças Hidrossanitárias", u"CHUVEIRO"),
            ((u"torneira", u"misturador", u"registro"), u"Peças Hidrossanitárias", u"TORNEIRA"),
            ((u"cuba", u"bacia", u"vaso", u"banheira"), u"Peças Hidrossanitárias", u"CUBA / LOUÇA"),
            ((u"coifa", u"exaustor", u"split", u"ar-condicionado", u"hi-wall"), u"Equipamento Mecânico", u"CLIMATIZAÇÃO"),
            ((u"lumin", u"pendente", u"arandela", u"plafon"), u"Luminárias", u"LUMINÁRIA"),
            ((u"geladeira", u"refrigerador", u"fogao", u"cooktop", u"forno", u"aquecedor"), u"Equipamento Especial", u"ELETRODOMÉSTICO"),
            ((u"armario", u"gabinete", u"bancada", u"pia"), u"Gabinetes / Marcenaria", u"MARCENARIA"),
            ((u"tv", u"telev", u"tomada"), u"Equipamento Elétrico", u"ELETRÔNICO"),
            ((u"sofa", u"cadeira", u"poltrona", u"mesa", u"banco"), u"Mobiliário", u"MOBILIÁRIO"),
        ]
        for termos, cat_r, tp_r in regras:
            if any(t in low for t in termos):
                categoria = cat_r
                tipo_produto = tp_r
                break
        if "blocos" in caminho_low and tipo_produto == u"BLOCO 3D":
            categoria = u"Modelo Genérico"

    titulo = base
    if titulo.lower().startswith("autobim_"):
        titulo = titulo[8:]
    titulo = titulo.replace("_", " ").strip() or base

    return {
        "titulo": titulo,
        "origem": origem,
        "categoria": categoria,
        "tipo_produto": tipo_produto,
    }


def carregar_catalogo_json(catalogo_path=CATALOGO_PATH):
    """Le o arquivo JSON do catalogo AutoBIM retornando dict seguro."""
    if not catalogo_path or not os.path.isfile(catalogo_path):
        return {"versao": 1, "itens": []}
    try:
        with codecs.open(catalogo_path, "r", encoding="utf-8") as f:
            dados = json.load(f)
        if isinstance(dados, dict) and isinstance(dados.get("itens"), list):
            return dados
    except Exception:
        pass
    return {"versao": 1, "itens": []}


def salvar_catalogo_json(dados, catalogo_path=CATALOGO_PATH):
    """Persiste o dicionario do catalogo AutoBIM em UTF-8."""
    pasta = os.path.dirname(catalogo_path)
    if pasta and not os.path.isdir(pasta):
        os.makedirs(pasta)
    payload = {
        "versao": 1,
        "itens": list((dados or {}).get("itens") or []),
    }
    with codecs.open(catalogo_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)


def registrar_familia_catalogo(
    caminho_rfa,
    origem,
    categoria,
    tipo_produto=u"",
    fabricante=u"",
    modelo=u"",
    dimensoes=u"",
    receita=None,
    thumb_path=u"",
    titulo=u"",
    catalogo_path=CATALOGO_PATH,
):
    """Registra ou atualiza uma familia .rfa no catalogo unificado preservando favoritos."""
    if not caminho_rfa:
        return None
    dados = carregar_catalogo_json(catalogo_path)
    itens = list(dados.get("itens") or [])
    chave = _chave_caminho(caminho_rfa)
    agora = float(time.time())

    inf = inferir_metadados_rfa(caminho_rfa)
    titulo_final = unicode(titulo or u"").strip() or inf["titulo"]
    tp_raw = unicode(tipo_produto or u"").strip()
    if not tp_raw or _norm_ascii(tp_raw).startswith("autom"):
        tp_final = inf["tipo_produto"]
    else:
        tp_final = tp_raw
    cat_final = unicode(categoria or u"").strip() or inf["categoria"]

    existente = None
    nova_lista = []
    for it in itens:
        if _chave_caminho(it.get("caminho_rfa", u"")) == chave:
            existente = it
        else:
            nova_lista.append(it)

    thumb_final = unicode(thumb_path or u"")
    if not thumb_final and existente:
        thumb_final = unicode(existente.get("thumb_path") or u"")

    registro = {
        "caminho_rfa": os.path.abspath(unicode(caminho_rfa)),
        "nome_arquivo": os.path.basename(unicode(caminho_rfa)),
        "titulo": titulo_final,
        "origem": unicode(origem or inf["origem"]),
        "categoria": cat_final,
        "tipo_produto": tp_final.upper() if tp_final else u"",
        "fabricante": unicode(fabricante or u"").strip(),
        "modelo": unicode(modelo or u"").strip(),
        "dimensoes": unicode(dimensoes or u"").strip(),
        "thumb_path": thumb_final,
        "favorito": bool(existente.get("favorito", False)) if existente else False,
        "criado_em": float(existente.get("criado_em", agora)) if existente else agora,
        "atualizado_em": agora,
        "ultimo_uso": float(existente.get("ultimo_uso", 0.0)) if existente else 0.0,
        "receita": dict(receita) if isinstance(receita, dict) else (existente.get("receita") if existente else {}),
    }
    nova_lista.append(registro)
    salvar_catalogo_json({"versao": 1, "itens": nova_lista}, catalogo_path=catalogo_path)
    return registro


def marcar_uso_catalogo(caminho_rfa, catalogo_path=CATALOGO_PATH):
    """Atualiza timestamp de ultimo uso para a colecao Recentes."""
    dados = carregar_catalogo_json(catalogo_path)
    itens = list(dados.get("itens") or [])
    chave = _chave_caminho(caminho_rfa)
    alterou = False
    for it in itens:
        if _chave_caminho(it.get("caminho_rfa", u"")) == chave:
            it["ultimo_uso"] = float(time.time())
            alterou = True
            break
    if alterou:
        salvar_catalogo_json({"versao": 1, "itens": itens}, catalogo_path=catalogo_path)


def alternar_favorito_catalogo(caminho_rfa, catalogo_path=CATALOGO_PATH):
    """Alterna flag favorito no catalogo JSON e retorna o novo estado."""
    dados = carregar_catalogo_json(catalogo_path)
    itens = list(dados.get("itens") or [])
    chave = _chave_caminho(caminho_rfa)
    novo_val = False
    encontrou = False
    for it in itens:
        if _chave_caminho(it.get("caminho_rfa", u"")) == chave:
            novo_val = not bool(it.get("favorito", False))
            it["favorito"] = novo_val
            encontrou = True
            break
    if encontrou:
        salvar_catalogo_json({"versao": 1, "itens": itens}, catalogo_path=catalogo_path)
    return novo_val


def escanear_catalogo_familias(pasta_raiz=GENERATED_DIR, catalogo_path=CATALOGO_PATH):
    """Mescla catalogo salvo com todos os .rfa existentes em pasta_raiz (ignorando backups e subfamilias).

    Consulta somente leitura: nao grava o catalogo JSON nem altera o modelo;
    itens novos/removidos existem apenas na lista devolvida, em memoria.
    """
    dados = carregar_catalogo_json(catalogo_path)
    por_chave = {}
    for it in (dados.get("itens") or []):
        cam = it.get("caminho_rfa")
        if cam and os.path.isfile(cam):
            por_chave[_chave_caminho(cam)] = dict(it)

    pasta_u = unicode(pasta_raiz or u"")
    if pasta_u and os.path.isdir(pasta_u):
        for root_dir, dirs, files in os.walk(pasta_u):
            dirs[:] = [d for d in dirs if d.lower() not in PASTAS_IGNORADAS_SCAN]
            for fn in files:
                if not fn.lower().endswith(".rfa"):
                    continue
                if eh_backup_revit_rfa(fn):
                    continue
                fp = os.path.abspath(os.path.join(root_dir, fn))
                ch = _chave_caminho(fp)
                if ch not in por_chave:
                    inf = inferir_metadados_rfa(fp, pasta_raiz=pasta_raiz)
                    try:
                        mtime = float(os.path.getmtime(fp))
                    except Exception:
                        mtime = float(time.time())
                    por_chave[ch] = {
                        "caminho_rfa": fp,
                        "nome_arquivo": fn,
                        "titulo": inf["titulo"],
                        "origem": inf["origem"],
                        "categoria": inf["categoria"],
                        "tipo_produto": inf["tipo_produto"],
                        "fabricante": u"",
                        "modelo": u"",
                        "dimensoes": u"",
                        "thumb_path": u"",
                        "favorito": False,
                        "criado_em": mtime,
                        "atualizado_em": mtime,
                        "ultimo_uso": 0.0,
                        "receita": {},
                    }
                else:
                    it_ex = por_chave[ch]
                    tp = it_ex.get("thumb_path") or u""
                    if tp and not os.path.isfile(tp):
                        it_ex["thumb_path"] = u""

    lista = list(por_chave.values())
    lista.sort(key=lambda x: float(x.get("atualizado_em", 0.0)), reverse=True)
    return lista


def item_catalogo_por_caminho(caminho_rfa, catalogo_path=CATALOGO_PATH):
    """Retorna o item do catalogo correspondente ao caminho, ou None.

    Somente leitura: nao grava o catalogo.
    """
    if not caminho_rfa:
        return None
    chave = _chave_caminho(caminho_rfa)
    dados = carregar_catalogo_json(catalogo_path)
    for it in (dados.get("itens") or []):
        if isinstance(it, dict) and _chave_caminho(it.get("caminho_rfa", u"")) == chave:
            return dict(it)
    return None


def _eid_int_bib(elem_or_id):
    if elem_or_id is None:
        return None
    eid = getattr(elem_or_id, "Id", elem_or_id)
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


def _nome_elemento(el):
    """Nome do elemento sem depender de el.Name.

    Em alguns tipos (ex.: WallType) o acesso a .Name levanta
    AttributeError no IronPython, e getattr(el, "Name", u"") mascara a
    falha devolvendo "". Tenta, nesta ordem: Element.Name.__get__,
    el.Name e os parametros ALL_MODEL_TYPE_NAME/SYMBOL_NAME_PARAM.
    """
    if el is None:
        return u""
    if Element is not None:
        try:
            val = Element.Name.__get__(el)
            if val:
                return unicode(val)
        except Exception:
            pass
    try:
        val = getattr(el, "Name", None)
        if val:
            return unicode(val)
    except Exception:
        pass
    if BuiltInParameter is not None:
        for bip in (BuiltInParameter.ALL_MODEL_TYPE_NAME,
                    BuiltInParameter.SYMBOL_NAME_PARAM):
            try:
                p = el.get_Parameter(bip)
                if p and p.HasValue and p.AsString():
                    return unicode(p.AsString())
            except Exception:
                pass
    return u""


def _resumo_familia(doc, fam):
    tipos = []
    try:
        simbolo_ids = list(fam.GetFamilySymbolIds() or [])
    except Exception:
        simbolo_ids = []
    for sid in simbolo_ids:
        sym = None
        try:
            sym = doc.GetElement(sid)
        except Exception:
            sym = None
        if sym is None:
            continue
        tipos.append({
            "id": _eid_int_bib(sym),
            "nome": _nome_elemento(sym),
            "ativo": bool(getattr(sym, "IsActive", False)),
        })
    tipos.sort(key=lambda t: t["nome"].lower())
    return {
        "id": _eid_int_bib(fam),
        "nome": _nome_elemento(fam),
        "tipos": tipos,
    }


def _familia_elemento_por_nome(doc, nome):
    """Elemento Family homonimo ja carregado, ou None (somente leitura).

    Devolve o ELEMENTO, sem reconstruir ElementId a partir do id
    numerico: no Revit 2026 o construtor ElementId(int) nao aceita
    mais int do IronPython (exige Int64) e a reconstrucao falhava
    em silencio, fazendo um reload sem alteracao parecer recusa
    (validacao 2a). Quem precisa do elemento usa este helper.
    """
    alvo = unicode(nome or u"").strip()
    if not alvo or doc is None:
        return None
    familias = []
    if FilteredElementCollector is not None and Family is not None:
        try:
            familias = list(FilteredElementCollector(doc).OfClass(Family))
        except Exception:
            familias = []
    for fam in familias:
        if _nome_elemento(fam) == alvo:
            return fam
    alvo_low = alvo.lower()
    for fam in familias:
        if _nome_elemento(fam).lower() == alvo_low:
            return fam
    return None


def familia_por_nome(doc, nome):
    """Coleta a familia homonima ja carregada no documento (somente leitura).

    Devolve {"id", "nome", "tipos": [{"id", "nome", "ativo"}]} ou None.
    A comparacao e exata, com fallback sem diferenciar maiusculas.
    """
    fam = _familia_elemento_por_nome(doc, nome)
    if fam is None:
        return None
    return _resumo_familia(doc, fam)


def filtrar_catalogo_familias(
    itens,
    colecao="todas",
    categoria=None,
    tipo_produto=None,
    busca=u"",
    ordem="mais_novas",
):
    """Filtra e ordena itens do catalogo conforme sidebar, busca e ordenacao."""
    col_l = unicode(colecao or "todas").lower()
    cat_l = unicode(categoria or u"").strip().lower()
    tp_l = unicode(tipo_produto or u"").strip().lower()
    busca_l = _norm_ascii(busca).strip()

    filtrados = []
    for it in (itens or []):
        if col_l == "blocos" and it.get("origem") != "blocos":
            continue
        if col_l == "esquadrias" and it.get("origem") != "esquadrias":
            continue
        if col_l == "nichos" and it.get("origem") != "nichos":
            continue
        if col_l == "favoritas" and not bool(it.get("favorito", False)):
            continue
        if col_l == "recentes" and float(it.get("ultimo_uso", 0.0)) <= 0.0:
            continue

        if cat_l and cat_l != u"todas":
            if unicode(it.get("categoria") or u"").strip().lower() != cat_l:
                continue

        if tp_l and tp_l != u"todos":
            if unicode(it.get("tipo_produto") or u"").strip().lower() != tp_l:
                continue

        if busca_l:
            blob = _norm_ascii(u" ".join([
                unicode(it.get("titulo") or u""),
                unicode(it.get("tipo_produto") or u""),
                unicode(it.get("fabricante") or u""),
                unicode(it.get("modelo") or u""),
                unicode(it.get("categoria") or u""),
                unicode(it.get("nome_arquivo") or u""),
            ]))
            if busca_l not in blob:
                continue

        filtrados.append(it)

    ord_l = unicode(ordem or "mais_novas").lower()
    if ord_l == "nome":
        filtrados.sort(key=lambda x: _norm_ascii(x.get("titulo") or u""))
    elif ord_l == "categoria":
        filtrados.sort(key=lambda x: (_norm_ascii(x.get("categoria") or u""), _norm_ascii(x.get("titulo") or u"")))
    elif ord_l == "recentes":
        filtrados.sort(key=lambda x: (float(x.get("ultimo_uso", 0.0)), float(x.get("atualizado_em", 0.0))), reverse=True)
    else:
        filtrados.sort(key=lambda x: float(x.get("atualizado_em", 0.0)), reverse=True)
    return filtrados


def _codificar_png_rgb(largura, altura, buf_rgb):
    raw_rows = bytearray()
    stride = largura * 3
    for y in range(altura):
        raw_rows.append(0)
        ini = y * stride
        raw_rows.extend(buf_rgb[ini:ini + stride])
    ihdr = struct.pack(">IIBBBBB", largura, altura, 8, 2, 0, 0, 0)
    idat = zlib.compress(bytes(raw_rows), 6)

    def _chunk(tag, dados):
        return struct.pack(">I", len(dados)) + tag + dados + struct.pack(">I", zlib.crc32(tag + dados) & 0xFFFFFFFF)

    return b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", idat) + _chunk(b"IEND", b"")


def renderizar_miniatura_bloco_png(partes, largura_px=240, altura_px=180):
    """Renderiza miniatura isometrica sombreada de partes 3D em bytes PNG."""
    w = max(80, int(largura_px))
    h = max(60, int(altura_px))
    bg = (241, 245, 249)
    buf = bytearray(bg * (w * h))

    # Coleta triangulos visiveis com amostragem caso o modelo seja muito denso
    tris_brutos = []
    for p in (partes or []):
        if not p.get("visivel", True):
            continue
        verts = p.get("vertices") or []
        tris = p.get("triangulos") or []
        if not verts or not tris:
            continue
        rgb = p.get("rgb", (180, 188, 198))
        n_t = len(tris)
        passo = max(1, n_t // 900) if n_t > 900 else 1
        for i in range(0, n_t, passo):
            a, b, c = tris[i]
            if a < len(verts) and b < len(verts) and c < len(verts):
                tris_brutos.append((verts[a], verts[b], verts[c], rgb))

    if not tris_brutos:
        return _codificar_png_rgb(w, h, buf)

    # Limite global de ~1800 triangulos para rasterizacao rapida
    if len(tris_brutos) > 1800:
        passo_g = max(2, len(tris_brutos) // 1800)
        tris_brutos = tris_brutos[::passo_g]

    yaw = math.radians(-38.0)
    pitch = math.radians(24.0)
    cy, sy = math.cos(yaw), math.sin(yaw)
    cp, sp = math.cos(pitch), math.sin(pitch)

    def _proj(pt):
        x, y, z = float(pt[0]), float(pt[1]), float(pt[2])
        rx = x * cy - y * sy
        ry = x * sy + y * cy
        rz = z
        sx_v = rx
        sy_v = ry * sp + rz * cp
        sz_v = ry * cp - rz * sp
        return (sx_v, sy_v, sz_v)

    tris_proj = []
    min_u, max_u = 1e18, -1e18
    min_v, max_v = 1e18, -1e18
    for p0, p1, p2, rgb in tris_brutos:
        q0 = _proj(p0)
        q1 = _proj(p1)
        q2 = _proj(p2)
        for q in (q0, q1, q2):
            if q[0] < min_u:
                min_u = q[0]
            if q[0] > max_u:
                max_u = q[0]
            if q[1] < min_v:
                min_v = q[1]
            if q[1] > max_v:
                max_v = q[1]

        # Normal e sombreamento direcional suave
        ux, uy, uz = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
        vx, vy, vz = p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2]
        nx = uy * vz - uz * vy
        ny = uz * vx - ux * vz
        nz = ux * vy - uy * vx
        nl = math.sqrt(nx * nx + ny * ny + nz * nz)
        if nl > 1e-12:
            nx, ny, nz = nx / nl, ny / nl, nz / nl
        luz = max(0.35, min(1.12, 0.62 + 0.42 * abs(0.45 * nx - 0.55 * ny + 0.70 * nz)))
        cor = (
            max(15, min(250, int(rgb[0] * luz))),
            max(15, min(250, int(rgb[1] * luz))),
            max(15, min(250, int(rgb[2] * luz))),
        )
        z_med = (q0[2] + q1[2] + q2[2]) / 3.0
        tris_proj.append((z_med, q0, q1, q2, cor))

    span_u = max(1e-5, max_u - min_u)
    span_v = max(1e-5, max_v - min_v)
    escala = min((w * 0.76) / span_u, (h * 0.76) / span_v)
    cu = 0.5 * (min_u + max_u)
    cv = 0.5 * (min_v + max_v)
    ox = w * 0.5
    oy = h * 0.5

    # Ordena de tras para frente (Painter)
    tris_proj.sort(key=lambda item: item[0], reverse=True)

    for _, q0, q1, q2, cor in tris_proj:
        x0 = ox + (q0[0] - cu) * escala
        y0 = oy - (q0[1] - cv) * escala
        x1 = ox + (q1[0] - cu) * escala
        y1 = oy - (q1[1] - cv) * escala
        x2 = ox + (q2[0] - cu) * escala
        y2 = oy - (q2[1] - cv) * escala

        area = (x1 - x0) * (y2 - y0) - (y1 - y0) * (x2 - x0)
        if abs(area) < 0.25:
            continue

        bx0 = max(0, int(math.floor(min(x0, x1, x2))))
        bx1 = min(w - 1, int(math.ceil(max(x0, x1, x2))))
        by0 = max(0, int(math.floor(min(y0, y1, y2))))
        by1 = min(h - 1, int(math.ceil(max(y0, y1, y2))))
        cr, cg, cb = cor
        sinal = 1.0 if area > 0.0 else -1.0

        for py in range(by0, by1 + 1):
            cy_p = py + 0.5
            row_off = py * w * 3
            for px in range(bx0, bx1 + 1):
                cx_p = px + 0.5
                e0 = ((x1 - x0) * (cy_p - y0) - (y1 - y0) * (cx_p - x0)) * sinal
                if e0 < -0.1:
                    continue
                e1 = ((x2 - x1) * (cy_p - y1) - (y2 - y1) * (cx_p - x1)) * sinal
                if e1 < -0.1:
                    continue
                e2 = ((x0 - x2) * (cy_p - y2) - (y0 - y2) * (cx_p - x2)) * sinal
                if e2 < -0.1:
                    continue
                idx_p = row_off + px * 3
                buf[idx_p] = cr
                buf[idx_p + 1] = cg
                buf[idx_p + 2] = cb

    return _codificar_png_rgb(w, h, buf)


def salvar_thumb_png(caminho_rfa, png_bytes, thumbs_dir=THUMBS_DIR):
    """Salva miniatura PNG para uma familia no cache .thumbs e retorna o caminho."""
    if not png_bytes or not caminho_rfa:
        return u""
    if not os.path.isdir(thumbs_dir):
        os.makedirs(thumbs_dir)
    base = re.sub(r"[^A-Za-z0-9_\-]+", "_", os.path.splitext(os.path.basename(unicode(caminho_rfa)))[0]).strip("_")
    out_p = os.path.join(thumbs_dir, (base or "familia") + ".png")
    with open(out_p, "wb") as f:
        f.write(png_bytes)
    return out_p


# ==============================================================================
# INTERFACE WPF BIBLIOTECA AUTOBIM
# ==============================================================================

PASSOS_GUIA = (
    ("tb_busca", None, u"Encontre uma família",
     u"Pesquise pelo nome. Combine a busca com os filtros da barra lateral."),
    ("guia_filtros", None, u"Filtre o catálogo",
     u"Combine coleção, categoria e tipo de produto para reduzir a lista."),
    ("sl_zoom", "cb_ordem", u"Ajuste a visualização",
     u"Mude o tamanho das miniaturas e a ordem das famílias."),
    ("guia_catalogo", None, u"Explore os resultados",
     u"Selecione um cartão para conferir a família. Use as ações do cartão para inserir ou editar. Se a lista estiver vazia, revise os filtros ou crie uma família."),
    ("btn_novo_bloco", "btn_nova_esquadria", u"Adicione famílias",
     u"Abra o Conversor de Blocos ou o Gerador de Esquadrias para adicionar ao catálogo."),
)

XAML_BIBLIOTECA_AUTOBIM = u"""<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="AutoBIM - Biblioteca de Famílias"
        Width="1160" Height="820" MinWidth="960" MinHeight="660"
        WindowStartupLocation="CenterScreen" Background="#F8FAFC">
    <Window.Resources>
        <Style x:Key="SecTitle" TargetType="TextBlock">
            <Setter Property="FontSize" Value="11"/>
            <Setter Property="FontWeight" Value="Bold"/>
            <Setter Property="Foreground" Value="#64748B"/>
            <Setter Property="Margin" Value="0,6,0,6"/>
        </Style>
""" + XAML_OPCAO_C + u"""
    </Window.Resources>

    <Grid Background="#F8FAFC">
        <Grid.RowDefinitions>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="*"/>
            <RowDefinition Height="Auto"/>
        </Grid.RowDefinitions>

        <Border Grid.Row="0" x:Name="brd_cabecalho" Style="{StaticResource CabecalhoClaro}">
            <DockPanel>
                <Image x:Name="img_comando" Width="36" Height="36" Stretch="Uniform"
                       VerticalAlignment="Center" Margin="0,0,14,0"/>
                <StackPanel DockPanel.Dock="Right" Orientation="Horizontal" VerticalAlignment="Center" Margin="14,0,0,0">
                    <Button x:Name="btn_novo_bloco" Content="Converter bloco 3D"
                            Style="{StaticResource SecondaryCta}" Margin="0,0,8,0"/>
                    <Button x:Name="btn_nova_esquadria" Content="Criar esquadria"
                            Style="{StaticResource SecondaryCta}" Margin="0,0,10,0"/>
                    <Button x:Name="btn_como_usar" Content="Como usar" Style="{StaticResource PrimaryCta}" Foreground="White"/>
                </StackPanel>
                <StackPanel VerticalAlignment="Center">
                    <TextBlock Text="Biblioteca AutoBIM" Style="{StaticResource TituloCabecalhoClaro}"/>
                    <TextBlock Text="Encontre, insira e edite as famílias do seu catálogo."
                               Style="{StaticResource DescricaoCabecalhoClaro}"/>
                </StackPanel>
            </DockPanel>
        </Border>

        <!-- Barra de Busca, Modo Local/Online, Contagem, Zoom e Ordem -->
        <Border Grid.Row="1" Background="#FFFFFF" BorderBrush="#E2E8F0" BorderThickness="0,0,0,1" Padding="18,10">
            <Grid>
                <Grid.ColumnDefinitions>
                    <ColumnDefinition Width="Auto"/>
                    <ColumnDefinition Width="*"/>
                    <ColumnDefinition Width="Auto"/>
                </Grid.ColumnDefinitions>
                <StackPanel Grid.Column="0" Orientation="Horizontal" VerticalAlignment="Center" Margin="0,0,12,0">
                    <Button x:Name="btn_modo_local" Content="Local" Style="{StaticResource PillBtn}" Margin="0,0,4,0"/>
                    <Button x:Name="btn_modo_online" Content="Online" Style="{StaticResource PillBtn}" Margin="0"/>
                </StackPanel>
                <Grid Grid.Column="1" Margin="0,0,16,0">
                    <TextBox x:Name="tb_busca" Height="32" VerticalContentAlignment="Center" Padding="10,0" FontSize="12.5"
                             ToolTip="Busque por produto, marca, modelo ou categoria"/>
                </Grid>
                <StackPanel Grid.Column="2" Orientation="Horizontal" VerticalAlignment="Center">
                    <TextBlock x:Name="lbl_contagem" Text="0 famílias" FontSize="11.5" Foreground="#64748B" VerticalAlignment="Center" Margin="0,0,14,0"/>
                    <TextBlock Text="Tamanho:" FontSize="11.5" Foreground="#64748B" VerticalAlignment="Center" Margin="0,0,6,0"/>
                    <Slider x:Name="sl_zoom" Minimum="168" Maximum="255" Value="196" Width="90" VerticalAlignment="Center" Margin="0,0,14,0"/>
                    <TextBlock Text="Ordem:" FontSize="11.5" Foreground="#64748B" VerticalAlignment="Center" Margin="0,0,6,0"/>
                    <ComboBox x:Name="cb_ordem" Width="155" Height="28" VerticalContentAlignment="Center"/>
                </StackPanel>
            </Grid>
        </Border>

        <!-- Corpo: Sidebar Esquerda + Grade de Cards -->
        <Grid Grid.Row="2" Margin="16,12,16,8">
            <Grid.ColumnDefinitions>
                <ColumnDefinition Width="228"/>
                <ColumnDefinition Width="16"/>
                <ColumnDefinition Width="*"/>
            </Grid.ColumnDefinitions>

            <!-- Sidebar Filtros -->
            <Border x:Name="guia_filtros" Grid.Column="0" Background="#FFFFFF" BorderBrush="#E2E8F0" BorderThickness="1" CornerRadius="8" Padding="12,10">
                <ScrollViewer VerticalScrollBarVisibility="Auto">
                    <StackPanel>
                        <TextBlock Text="COLEÇÕES" Style="{StaticResource SecTitle}" Margin="0,2,0,6"/>
                        <StackPanel x:Name="pnl_colecoes" Margin="0,0,0,12"/>

                        <Border Height="1" Background="#F1F5F9" Margin="0,0,0,10"/>

                        <Grid Margin="0,0,0,6">
                            <Grid.ColumnDefinitions>
                                <ColumnDefinition Width="*"/>
                                <ColumnDefinition Width="Auto"/>
                            </Grid.ColumnDefinitions>
                            <TextBlock Grid.Column="0" Text="CATEGORIA" Style="{StaticResource SecTitle}" Margin="0"/>
                            <Button x:Name="btn_limpar_filtros" Grid.Column="1" Content="Limpar" Style="{StaticResource SecondaryCta}" Padding="8,2" FontSize="10.5"/>
                        </Grid>
                        <StackPanel x:Name="pnl_categorias" Margin="0,0,0,12"/>

                        <Border Height="1" Background="#F1F5F9" Margin="0,0,0,10"/>

                        <TextBlock Text="TIPO DO PRODUTO" Style="{StaticResource SecTitle}" Margin="0,0,0,6"/>
                        <WrapPanel x:Name="pnl_tipos"/>
                    </StackPanel>
                </ScrollViewer>
            </Border>

            <!-- Grade de Familias -->
            <ScrollViewer Grid.Column="2" VerticalScrollBarVisibility="Auto" Padding="0,0,4,0">
                <StackPanel>
                    <WrapPanel x:Name="pnl_cards"/>
                    <Border x:Name="brd_vazio" Visibility="Collapsed" Background="#FFFFFF" BorderBrush="#E2E8F0" BorderThickness="1" CornerRadius="8" Padding="30" Margin="0,12,0,0">
                        <StackPanel HorizontalAlignment="Center">
                            <TextBlock x:Name="lbl_vazio_titulo" Text="Nenhuma família encontrada com esses filtros." FontSize="13.5" FontWeight="SemiBold" Foreground="#0F172A" HorizontalAlignment="Center" Margin="0,0,0,4"/>
                            <TextBlock x:Name="lbl_vazio_sub" Text="Crie novas famílias com os botões acima ou limpe os filtros da barra lateral." FontSize="11.5" Foreground="#64748B" HorizontalAlignment="Center" TextWrapping="Wrap"/>
                        </StackPanel>
                    </Border>
                </StackPanel>
            </ScrollViewer>
        </Grid>

        <!-- Barra Inferior -->
        <Border Grid.Row="3" Background="#FFFFFF" BorderBrush="#E2E8F0" BorderThickness="0,1,0,0" Padding="18,10">
            <Grid>
                <Grid.ColumnDefinitions>
                    <ColumnDefinition Width="*"/>
                    <ColumnDefinition Width="Auto"/>
                </Grid.ColumnDefinitions>
                <StackPanel Grid.Column="0" Orientation="Horizontal" VerticalAlignment="Center">
                    <TextBlock x:Name="lbl_selecionado_info" Text="Selecione uma família ou clique em Inserir / Editar diretamente no card." FontSize="11.5" Foreground="#475569" VerticalAlignment="Center" Margin="0,0,14,0"/>
                    <Button x:Name="btn_abrir_editor" Content="Abrir .RFA no Revit" Style="{StaticResource SecondaryCta}" Padding="10,4" Margin="0,0,6,0" Visibility="Collapsed"/>
                    <Button x:Name="btn_abrir_pasta" Content="Abrir pasta" Style="{StaticResource SecondaryCta}" Padding="10,4" Margin="0,0,6,0" Visibility="Collapsed"/>
                    <Button x:Name="btn_excluir_rfa" Content="Excluir" Style="{StaticResource SecondaryCta}" Padding="10,4" Visibility="Collapsed"/>
                </StackPanel>
                <StackPanel Grid.Column="1" Orientation="Horizontal">
                    <Button x:Name="btn_atualizar" Content="Atualizar lista" Style="{StaticResource SecondaryCta}" Margin="0,0,8,0"/>
                    <Button x:Name="btn_fechar" Content="Fechar" Style="{StaticResource SecondaryCta}"/>
                </StackPanel>
            </Grid>
        </Border>
    </Grid>
</Window>
"""


def _thumb_para_bitmap_wpf(thumb_path):
    if BitmapImage is None or not thumb_path or not os.path.isfile(thumb_path):
        return None
    try:
        from System import Uri, UriKind
        bi = BitmapImage()
        bi.BeginInit()
        bi.UriSource = Uri(thumb_path, UriKind.Absolute)
        bi.CacheOption = BitmapCacheOption.OnLoad
        bi.EndInit()
        bi.Freeze()
        return bi
    except Exception:
        return None


def _baixar_bytes_thumb_https(url, timeout=5.0, max_bytes=5 * 1024 * 1024):
    try:
        from urllib.request import Request as _Req, urlopen as _open
    except ImportError:
        from urllib2 import Request as _Req, urlopen as _open
    req = _Req(url, headers={"User-Agent": "AutoBIM-Catalog/1.0"})
    resp = _open(req, timeout=timeout)
    try:
        dados = resp.read(max_bytes + 1)
    finally:
        try:
            resp.close()
        except Exception:
            pass
    if not dados or len(dados) > max_bytes:
        return None
    return dados


def _obter_caminho_thumb_online(item, thumbs_dir=THUMBS_DIR, falhos=None, fetcher=None):
    """Resolve miniatura de um item online usando cache local ou download HTTPS."""
    item_id = unicode(item.get("id") or u"").strip()
    if not item_id:
        return u""
    versao = unicode(item.get("versao") or u"0").strip()
    url_thumb = unicode(item.get("url_thumb") or u"").strip()

    ext = u".png"
    if url_thumb:
        low_url = url_thumb.lower().split(u"?", 1)[0]
        for cand in (u".png", u".jpg", u".jpeg", u".webp"):
            if low_url.endswith(cand):
                ext = cand
                break

    id_seg = re.sub(r"[^a-zA-Z0-9_-]+", u"_", item_id)
    ver_seg = re.sub(r"[^a-zA-Z0-9_.-]+", u"_", versao)
    cache_path = os.path.join(thumbs_dir, u"online_%s_%s%s" % (id_seg, ver_seg, ext))
    if os.path.isfile(cache_path) and os.path.getsize(cache_path) > 0:
        return cache_path

    if url_thumb and url_thumb.lower().startswith(u"https://"):
        if falhos is None or url_thumb not in falhos:
            try:
                fn = fetcher if fetcher is not None else _baixar_bytes_thumb_https
                dados = fn(url_thumb)
                if dados:
                    if not os.path.isdir(thumbs_dir):
                        os.makedirs(thumbs_dir)
                    part_path = cache_path + u".part"
                    with open(part_path, "wb") as ft:
                        ft.write(dados)
                    replace_fn = getattr(os, "replace", None)
                    if replace_fn is not None:
                        replace_fn(part_path, cache_path)
                    else:
                        if os.path.exists(cache_path):
                            os.remove(cache_path)
                        os.rename(part_path, cache_path)
                    return cache_path
            except Exception:
                pass
            if falhos is not None:
                falhos.add(url_thumb)

    # Fallback: miniatura ja salva localmente durante o download da familia
    fallback_path = os.path.join(thumbs_dir, id_seg + u".png")
    if os.path.isfile(fallback_path) and os.path.getsize(fallback_path) > 0:
        return fallback_path
    return u""


_BaseWPFWindowBib = forms.WPFWindow if (forms is not None and hasattr(forms, "WPFWindow")) else object


class BibliotecaAutoBIMWindow(_BaseWPFWindowBib):
    def __init__(self):
        forms.WPFWindow.__init__(self, XAML_BIBLIOTECA_AUTOBIM, literal_string=True, handle_esc=False)
        try:
            aplicar_cabecalho(self, os.path.join(
                EXT_ROOT, "AutoBIM.tab", u"Criação e Biblioteca.panel",
                "BibliotecaAutoBIM.pushbutton", "icon.png"))
        except Exception:
            pass
        self.acao = None
        self.item_alvo = None
        self._modo_catalogo = "local"
        self._todos_itens = []
        self._itens_online = []
        self._erro_online = u""
        self._online_carregado = False
        self._thumbs_falhos = set()
        self._colecao = "todas"
        self._categoria = u""
        self._tipo_produto = u""
        self._card_largura = 196.0
        self._selecionado_chave = None
        self._suspend = True

        self._ordens = [
            ("mais_novas", u"Mais novas"),
            ("nome", u"Nome (A–Z)"),
            ("categoria", u"Categoria"),
            ("recentes", u"Usadas recentemente"),
        ]
        for _, rot in self._ordens:
            self.cb_ordem.Items.Add(rot)
        self.cb_ordem.SelectedIndex = 0

        from Snippets._ui_guia import conectar_guia
        self._guia = conectar_guia(self, lambda: PASSOS_GUIA)
        self._conectar_eventos()
        self._suspend = False
        self._atualizar_botoes_modo()
        self._recarregar_catalogo()

    @property
    def guia_catalogo(self):
        cards = self.pnl_cards.Children
        return cards[0] if cards.Count else self.brd_vazio

    def _conectar_eventos(self):
        self.btn_modo_local.Click += lambda s, e: self._alternar_modo_catalogo("local")
        self.btn_modo_online.Click += lambda s, e: self._alternar_modo_catalogo("online")
        self.btn_novo_bloco.Click += lambda s, e: self._disparar_acao("novo_bloco", None)
        self.btn_nova_esquadria.Click += lambda s, e: self._disparar_acao("nova_esquadria", None)
        self.tb_busca.TextChanged += lambda s, e: self._atualizar_grade()
        self.cb_ordem.SelectionChanged += lambda s, e: self._atualizar_grade()
        self.sl_zoom.ValueChanged += self._on_zoom_changed
        self.btn_limpar_filtros.Click += self._on_limpar_filtros
        self.btn_atualizar.Click += self._on_atualizar_lista
        self.btn_fechar.Click += lambda s, e: self.Close()

        self.btn_abrir_editor.Click += lambda s, e: self._disparar_selecionado("abrir_editor")
        self.btn_abrir_pasta.Click += self._on_abrir_pasta
        self.btn_excluir_rfa.Click += self._on_excluir_selecionado

    def _on_zoom_changed(self, s, e):
        if self._suspend:
            return
        try:
            self._card_largura = float(self.sl_zoom.Value)
            self._atualizar_grade()
        except Exception:
            pass

    def _atualizar_botoes_modo(self):
        if not HAS_WPF_BIB:
            return
        for btn, ativo in (
            (self.btn_modo_local, self._modo_catalogo == "local"),
            (self.btn_modo_online, self._modo_catalogo == "online"),
        ):
            btn.Background = SolidColorBrush(
                WpfColor.FromRgb(Byte(2), Byte(132), Byte(199)) if ativo else WpfColor.FromRgb(Byte(255), Byte(255), Byte(255))
            )
            btn.Foreground = SolidColorBrush(
                WpfColor.FromRgb(Byte(255), Byte(255), Byte(255)) if ativo else WpfColor.FromRgb(Byte(51), Byte(65), Byte(85))
            )
            btn.BorderBrush = SolidColorBrush(
                WpfColor.FromRgb(Byte(2), Byte(132), Byte(199)) if ativo else WpfColor.FromRgb(Byte(203), Byte(213), Byte(225))
            )

    def _alternar_modo_catalogo(self, modo):
        if modo == self._modo_catalogo:
            return
        self._modo_catalogo = modo
        self._colecao = "todas"
        self._categoria = u""
        self._tipo_produto = u""
        self._selecionado_chave = None
        self._atualizar_botoes_modo()
        if modo == "online" and not self._online_carregado:
            self._recarregar_online()
        else:
            self._atualizar_filtros_sidebar()
            self._atualizar_grade()

    def _on_atualizar_lista(self, s, e):
        if self._modo_catalogo == "online":
            self._recarregar_online()
        else:
            self._recarregar_catalogo()

    def _recarregar_online(self):
        from Snippets import _catalogo_online as co
        url, headers, permitir_local = obter_config_catalogo_online()
        self._erro_online = u""
        self._itens_online = []
        man = co.carregar_manifesto(url, headers=headers, permitir_local=permitir_local, timeout=12.0)
        self._online_carregado = True
        if not man.get("ok"):
            self._erro_online = u"; ".join(man.get("erros") or [u"Não foi possível consultar o catálogo online."])
        else:
            cat_local = carregar_catalogo_json()
            rv = _obter_versao_revit_atual()
            comp = co.comparar_catalogo_online(man, cat_local, ONLINE_DOWNLOAD_DIR, revit_version=rv)
            self._itens_online = list(comp.get("itens") or [])
        self._atualizar_filtros_sidebar()
        self._atualizar_grade()

    def _on_baixar_online(self, entry):
        from Snippets import _catalogo_online as co
        item = entry.get("item")
        status = entry.get("status")
        if not item:
            return
        url, headers, permitir_local = obter_config_catalogo_online()
        rv = _obter_versao_revit_atual()
        politica = co.POLITICA_BLOQUEAR

        if status in (co.STATUS_DESATUALIZADO, co.STATUS_CONFLITO_LOCAL):
            msg = u"%s\n\nComo deseja proceder?" % entry.get("motivo", u"Arquivo local diferente.")
            if forms is not None:
                escolha = forms.alert(
                    msg,
                    title=u"Catálogo Online — Conflito de Versão",
                    options=[u"Substituir (criar backup .bak)", u"Salvar como cópia", u"Cancelar"],
                )
                if escolha == u"Substituir (criar backup .bak)":
                    politica = co.POLITICA_SUBSTITUIR
                elif escolha == u"Salvar como cópia":
                    politica = co.POLITICA_COPIA
                else:
                    return
            else:
                return

        res = co.baixar_item_catalogo(
            item,
            ONLINE_DOWNLOAD_DIR,
            catalogo_path=CATALOGO_PATH,
            politica_conflito=politica,
            revit_version=rv,
            headers=headers,
            permitir_local=permitir_local,
        )
        if not res.get("ok"):
            if forms is not None:
                forms.alert(res.get("erro") or u"Falha ao baixar família.", title=u"Catálogo Online")
            return

        if forms is not None:
            det = u"Família salva em:\n%s" % res.get("caminho_rfa")
            if res.get("backup_path"):
                det += u"\n\nBackup criado:\n%s" % res.get("backup_path")
            forms.alert(det, title=u"Catálogo Online — Download Concluído")

        self._recarregar_catalogo()
        self._recarregar_online()

    def _on_limpar_filtros(self, s, e):
        self._colecao = "todas"
        self._categoria = u""
        self._tipo_produto = u""
        self.tb_busca.Text = u""
        self._atualizar_filtros_sidebar()
        self._atualizar_grade()

    def _recarregar_catalogo(self):
        self._todos_itens = escanear_catalogo_familias()
        self._atualizar_filtros_sidebar()
        self._atualizar_grade()

    def _disparar_acao(self, acao, item):
        self.acao = acao
        self.item_alvo = item
        self.Close()

    def _disparar_selecionado(self, acao):
        if not self._selecionado_chave:
            return
        for it in self._todos_itens:
            if _chave_caminho(it.get("caminho_rfa")) == self._selecionado_chave:
                self._disparar_acao(acao, it)
                return

    def _on_abrir_pasta(self, s, e):
        if not self._selecionado_chave:
            return
        for it in self._todos_itens:
            if _chave_caminho(it.get("caminho_rfa")) == self._selecionado_chave:
                cam = it.get("caminho_rfa")
                if cam and SysProcess is not None:
                    try:
                        SysProcess.Start("explorer.exe", '/select,"{}"'.format(cam))
                    except Exception:
                        pass
                return

    def _on_excluir_selecionado(self, s, e):
        if not self._selecionado_chave:
            return
        alvo = None
        for it in self._todos_itens:
            if _chave_caminho(it.get("caminho_rfa")) == self._selecionado_chave:
                alvo = it
                break
        if alvo is None:
            return
        if forms is not None:
            ok = forms.alert(
                u"Remover o arquivo '{}' do disco?".format(alvo.get("nome_arquivo")),
                title=u"Biblioteca AutoBIM",
                yes=True,
                no=True,
            )
            if not ok:
                return
        try:
            cam = alvo.get("caminho_rfa")
            if cam and os.path.isfile(cam):
                os.remove(cam)
            self._selecionado_chave = None
            self._recarregar_catalogo()
        except Exception as err:
            if forms is not None:
                forms.alert(u"Não foi possível excluir:\n{}".format(unicode(err)), title=u"Biblioteca AutoBIM")

    def _grid_len_star(self):
        from System.Windows import GridLength, GridUnitType
        return GridLength(1.0, GridUnitType.Star)

    def _grid_len_auto(self):
        from System.Windows import GridLength
        return GridLength.Auto

    def _criar_btn_sidebar(self, rotulo, contagem, ativo, callback):
        btn = WpfButton()
        btn.Style = self.FindResource("PillBtn")
        btn.Margin = WpfThickness(0, 0, 0, 3)
        btn.Padding = WpfThickness(9, 5, 9, 5)
        btn.Cursor = WpfCursors.Hand
        btn.HorizontalContentAlignment = WpfHAlign.Stretch
        btn.Background = SolidColorBrush(
            WpfColor.FromRgb(Byte(15), Byte(23), Byte(42)) if ativo else WpfColor.FromRgb(Byte(255), Byte(255), Byte(255))
        )

        g = WpfGrid()
        c0 = WpfColumnDefinition()
        c0.Width = self._grid_len_star()
        c1 = WpfColumnDefinition()
        c1.Width = self._grid_len_auto()
        g.ColumnDefinitions.Add(c0)
        g.ColumnDefinitions.Add(c1)

        tb_l = WpfTextBlock()
        tb_l.Text = rotulo
        tb_l.FontSize = 11.5
        tb_l.FontWeight = WpfFontWeights.SemiBold if ativo else WpfFontWeights.Normal
        tb_l.Foreground = SolidColorBrush(
            WpfColor.FromRgb(Byte(255), Byte(255), Byte(255)) if ativo else WpfColor.FromRgb(Byte(51), Byte(65), Byte(85))
        )
        tb_l.TextTrimming = WpfTextTrimming.CharacterEllipsis
        WpfGrid.SetColumn(tb_l, 0)
        g.Children.Add(tb_l)

        tb_c = WpfTextBlock()
        tb_c.Text = unicode(contagem)
        tb_c.FontSize = 11
        tb_c.Foreground = SolidColorBrush(
            WpfColor.FromRgb(Byte(203), Byte(213), Byte(225)) if ativo else WpfColor.FromRgb(Byte(148), Byte(163), Byte(184))
        )
        WpfGrid.SetColumn(tb_c, 1)
        g.Children.Add(tb_c)

        btn.Content = g
        btn.Click += callback
        return btn

    def _atualizar_filtros_sidebar(self):
        if not HAS_WPF_BIB:
            return

        if self._modo_catalogo == "online":
            fonte_itens = [e["item"] for e in (self._itens_online or [])]
            self.pnl_colecoes.Children.Clear()
            total = len(self._itens_online)
            n_blocos = sum(1 for x in fonte_itens if x.get("origem") == "blocos")
            n_esq = sum(1 for x in fonte_itens if x.get("origem") == "esquadrias")
            n_nichos = sum(1 for x in fonte_itens if x.get("origem") == "nichos")
            n_atu = sum(1 for e in self._itens_online if e.get("status") == u"desatualizado")
            for col_id, col_rot, cnt in (
                ("todas", u"Todas online", total),
                ("esquadrias", u"Esquadrias", n_esq),
                ("nichos", u"Nichos", n_nichos),
                ("blocos", u"Blocos 3D", n_blocos),
                ("desatualizadas", u"Com atualização", n_atu),
            ):
                def _make_col_cb(cid):
                    return lambda s, e: self._selecionar_colecao(cid)
                self.pnl_colecoes.Children.Add(self._criar_btn_sidebar(col_rot, cnt, self._colecao == col_id, _make_col_cb(col_id)))
        else:
            fonte_itens = self._todos_itens
            # 1) Colecoes
            self.pnl_colecoes.Children.Clear()
            total = len(self._todos_itens)
            n_blocos = sum(1 for x in self._todos_itens if x.get("origem") == "blocos")
            n_esq = sum(1 for x in self._todos_itens if x.get("origem") == "esquadrias")
            n_nichos = sum(1 for x in self._todos_itens if x.get("origem") == "nichos")
            n_fav = sum(1 for x in self._todos_itens if bool(x.get("favorito", False)))
            n_rec = sum(1 for x in self._todos_itens if float(x.get("ultimo_uso", 0.0)) > 0.0)

            for col_id, col_rot, cnt in (
                ("todas", u"Todas as famílias", total),
                ("blocos", u"Blocos 3D convertidos", n_blocos),
                ("esquadrias", u"Esquadrias geradas", n_esq),
                ("nichos", u"Nichos gerados", n_nichos),
                ("favoritas", u"Favoritas", n_fav),
                ("recentes", u"Usadas recentemente", n_rec),
            ):
                def _make_col_cb(cid):
                    return lambda s, e: self._selecionar_colecao(cid)
                self.pnl_colecoes.Children.Add(self._criar_btn_sidebar(col_rot, cnt, self._colecao == col_id, _make_col_cb(col_id)))

        # 2) Categorias
        self.pnl_categorias.Children.Clear()
        cats = {}
        for it in fonte_itens:
            c_nm = unicode(it.get("categoria") or u"Outros")
            cats[c_nm] = cats.get(c_nm, 0) + 1
        for c_nm in sorted(cats.keys()):
            ativo_c = (self._categoria.lower() == c_nm.lower())
            def _make_cat_cb(cn):
                return lambda s, e: self._selecionar_categoria(cn)
            self.pnl_categorias.Children.Add(self._criar_btn_sidebar(c_nm, cats[c_nm], ativo_c, _make_cat_cb(c_nm)))

        # 3) Chips de Tipo do Produto
        self.pnl_tipos.Children.Clear()
        tipos = sorted(set(unicode(it.get("tipo_produto") or u"") for it in fonte_itens if it.get("tipo_produto")))
        for tp in tipos:
            ativo_t = (self._tipo_produto.lower() == tp.lower())
            b = WpfButton()
            b.Style = self.FindResource("PillBtn")
            b.Content = tp
            b.Margin = WpfThickness(0, 0, 5, 5)
            b.Padding = WpfThickness(8, 3, 8, 3)
            b.FontSize = 10.5
            b.Cursor = WpfCursors.Hand
            b.Background = SolidColorBrush(
                WpfColor.FromRgb(Byte(2), Byte(132), Byte(199)) if ativo_t else WpfColor.FromRgb(Byte(248), Byte(250), Byte(252))
            )
            b.Foreground = SolidColorBrush(
                WpfColor.FromRgb(Byte(255), Byte(255), Byte(255)) if ativo_t else WpfColor.FromRgb(Byte(51), Byte(65), Byte(85))
            )
            b.BorderBrush = SolidColorBrush(
                WpfColor.FromRgb(Byte(2), Byte(132), Byte(199)) if ativo_t else WpfColor.FromRgb(Byte(203), Byte(213), Byte(225))
            )
            b.BorderThickness = WpfThickness(1)
            def _make_tp_cb(tv):
                return lambda s, e: self._selecionar_tipo(tv)
            b.Click += _make_tp_cb(tp)
            self.pnl_tipos.Children.Add(b)

    def _selecionar_colecao(self, col_id):
        self._colecao = col_id
        self._atualizar_filtros_sidebar()
        self._atualizar_grade()

    def _selecionar_categoria(self, cat_nm):
        if self._categoria.lower() == cat_nm.lower():
            self._categoria = u""
        else:
            self._categoria = cat_nm
        self._atualizar_filtros_sidebar()
        self._atualizar_grade()

    def _selecionar_tipo(self, tp_nm):
        if self._tipo_produto.lower() == tp_nm.lower():
            self._tipo_produto = u""
        else:
            self._tipo_produto = tp_nm
        self._atualizar_filtros_sidebar()
        self._atualizar_grade()

    def _atualizar_barra_selecao(self):
        if not HAS_WPF_BIB:
            return
        alvo = None
        if self._selecionado_chave:
            for it in self._todos_itens:
                if _chave_caminho(it.get("caminho_rfa")) == self._selecionado_chave:
                    alvo = it
                    break
        vis = WpfVisibility.Visible if alvo is not None else WpfVisibility.Collapsed
        self.btn_abrir_editor.Visibility = vis
        self.btn_abrir_pasta.Visibility = vis
        self.btn_excluir_rfa.Visibility = vis
        if alvo is not None:
            self.lbl_selecionado_info.Text = u"{} · {}".format(alvo.get("titulo"), alvo.get("categoria"))
        else:
            self.lbl_selecionado_info.Text = u"Selecione uma família ou clique em Inserir / Editar diretamente no card."

    def _atualizar_grade(self):
        if self._suspend or not HAS_WPF_BIB:
            return
        if self._modo_catalogo == "online":
            self._atualizar_grade_online()
            return
        if hasattr(self, "lbl_vazio_titulo"):
            self.lbl_vazio_titulo.Text = u"Nenhuma família encontrada com esses filtros."
            self.lbl_vazio_sub.Text = u"Crie novas famílias com os botões acima ou limpe os filtros da barra lateral."
        idx_ord = max(0, min(len(self._ordens) - 1, int(self.cb_ordem.SelectedIndex)))
        ord_key = self._ordens[idx_ord][0]
        itens_vis = filtrar_catalogo_familias(
            self._todos_itens,
            colecao=self._colecao,
            categoria=self._categoria,
            tipo_produto=self._tipo_produto,
            busca=self.tb_busca.Text,
            ordem=ord_key,
        )

        self.lbl_contagem.Text = u"{} família{}".format(len(itens_vis), u"" if len(itens_vis) == 1 else u"s")
        self.pnl_cards.Children.Clear()
        self.brd_vazio.Visibility = WpfVisibility.Collapsed if itens_vis else WpfVisibility.Visible

        w_card = max(168.0, min(255.0, float(self._card_largura)))
        h_thumb = w_card * 0.72

        for it in itens_vis:
            chave_it = _chave_caminho(it.get("caminho_rfa"))
            selecionado = (chave_it == self._selecionado_chave)

            card = WpfBorder()
            card.Width = w_card
            card.Margin = WpfThickness(0, 0, 12, 12)
            card.Padding = WpfThickness(8)
            card.Background = SolidColorBrush(WpfColor.FromRgb(Byte(255), Byte(255), Byte(255)))
            card.BorderBrush = SolidColorBrush(
                WpfColor.FromRgb(Byte(2), Byte(132), Byte(199)) if selecionado else WpfColor.FromRgb(Byte(226), Byte(232), Byte(240))
            )
            card.BorderThickness = WpfThickness(2 if selecionado else 1)
            card.CornerRadius = WpfCornerRadius(8)

            st = WpfStackPanel()

            # Area miniatura + botao favorito
            thumb_brd = WpfBorder()
            thumb_brd.Height = h_thumb
            thumb_brd.Background = SolidColorBrush(WpfColor.FromRgb(Byte(241), Byte(245), Byte(249)))
            thumb_brd.CornerRadius = WpfCornerRadius(5)
            thumb_brd.Margin = WpfThickness(0, 0, 0, 8)
            thumb_brd.ClipToBounds = True

            g_thumb = WpfGrid()
            bmp = _thumb_para_bitmap_wpf(it.get("thumb_path"))
            if bmp is not None and WpfImage is not None:
                img = WpfImage()
                img.Source = bmp
                img.Stretch = WpfStretch.Uniform
                g_thumb.Children.Add(img)
            else:
                tb_ph = WpfTextBlock()
                tb_ph.Text = u"NICHO" if it.get("origem") == "nichos" else (u"ESQ" if it.get("origem") == "esquadrias" else u"3D")
                tb_ph.FontSize = 22
                tb_ph.FontWeight = WpfFontWeights.Bold
                tb_ph.Foreground = SolidColorBrush(WpfColor.FromRgb(Byte(148), Byte(163), Byte(184)))
                tb_ph.HorizontalAlignment = WpfHAlign.Center
                tb_ph.VerticalAlignment = WpfVAlign.Center
                g_thumb.Children.Add(tb_ph)

            fav = bool(it.get("favorito", False))
            btn_fav = WpfButton()
            btn_fav.Style = self.FindResource("PillBtn")
            btn_fav.Content = u"♥" if fav else u"♡"
            btn_fav.ToolTip = u"Remover dos favoritos" if fav else u"Adicionar aos favoritos"
            btn_fav.Width = 24
            btn_fav.Height = 24
            btn_fav.FontSize = 13
            btn_fav.HorizontalAlignment = WpfHAlign.Right
            btn_fav.VerticalAlignment = WpfVAlign.Top
            btn_fav.Margin = WpfThickness(0, 5, 5, 0)
            btn_fav.Padding = WpfThickness(0)
            btn_fav.Cursor = WpfCursors.Hand
            btn_fav.Background = SolidColorBrush(WpfColor.FromRgb(Byte(255), Byte(255), Byte(255)))
            btn_fav.Foreground = SolidColorBrush(
                WpfColor.FromRgb(Byte(2), Byte(132), Byte(199)) if fav else WpfColor.FromRgb(Byte(148), Byte(163), Byte(184))
            )
            btn_fav.BorderBrush = SolidColorBrush(WpfColor.FromRgb(Byte(226), Byte(232), Byte(240)))
            btn_fav.BorderThickness = WpfThickness(1)
            def _make_fav_cb(cam):
                return lambda s, e: self._on_toggle_fav(cam)
            btn_fav.Click += _make_fav_cb(it.get("caminho_rfa"))
            g_thumb.Children.Add(btn_fav)

            thumb_brd.Child = g_thumb
            def _make_sel_cb(ch):
                return lambda s, e: self._on_selecionar_card(ch)
            thumb_brd.MouseLeftButtonUp += _make_sel_cb(chave_it)
            st.Children.Add(thumb_brd)

            # Titulo
            tb_tit = WpfTextBlock()
            tb_tit.Text = unicode(it.get("titulo") or it.get("nome_arquivo"))
            tb_tit.FontSize = 12
            tb_tit.FontWeight = WpfFontWeights.SemiBold
            tb_tit.Foreground = SolidColorBrush(WpfColor.FromRgb(Byte(15), Byte(23), Byte(42)))
            tb_tit.TextTrimming = WpfTextTrimming.CharacterEllipsis
            tb_tit.Margin = WpfThickness(0, 0, 0, 4)
            st.Children.Add(tb_tit)

            # Tag tipo + dimensoes
            g_meta = WpfGrid()
            g_meta.Margin = WpfThickness(0, 0, 0, 8)
            cm0 = WpfColumnDefinition()
            cm0.Width = self._grid_len_auto()
            cm1 = WpfColumnDefinition()
            cm1.Width = self._grid_len_star()
            g_meta.ColumnDefinitions.Add(cm0)
            g_meta.ColumnDefinitions.Add(cm1)

            brd_tp = WpfBorder()
            brd_tp.Background = SolidColorBrush(WpfColor.FromRgb(Byte(241), Byte(245), Byte(249)))
            brd_tp.BorderBrush = SolidColorBrush(WpfColor.FromRgb(Byte(203), Byte(213), Byte(225)))
            brd_tp.BorderThickness = WpfThickness(1)
            brd_tp.CornerRadius = WpfCornerRadius(4)
            brd_tp.Padding = WpfThickness(5, 1, 5, 1)
            brd_tp.Margin = WpfThickness(0, 0, 6, 0)
            tb_tp = WpfTextBlock()
            tb_tp.Text = unicode(it.get("tipo_produto") or it.get("categoria") or u"RFA")
            tb_tp.FontSize = 9.5
            tb_tp.FontWeight = WpfFontWeights.Bold
            tb_tp.Foreground = SolidColorBrush(WpfColor.FromRgb(Byte(51), Byte(65), Byte(85)))
            brd_tp.Child = tb_tp
            WpfGrid.SetColumn(brd_tp, 0)
            g_meta.Children.Add(brd_tp)

            tb_dim = WpfTextBlock()
            tb_dim.Text = unicode(it.get("dimensoes") or it.get("categoria") or u"")
            tb_dim.FontSize = 10
            tb_dim.Foreground = SolidColorBrush(WpfColor.FromRgb(Byte(100), Byte(116), Byte(139)))
            tb_dim.TextTrimming = WpfTextTrimming.CharacterEllipsis
            tb_dim.VerticalAlignment = WpfVAlign.Center
            WpfGrid.SetColumn(tb_dim, 1)
            g_meta.Children.Add(tb_dim)
            st.Children.Add(g_meta)

            # Botoes Inserir / Editar
            g_acts = WpfGrid()
            ca0 = WpfColumnDefinition()
            ca0.Width = self._grid_len_star()
            ca1 = WpfColumnDefinition()
            ca1.Width = self._grid_len_star()
            g_acts.ColumnDefinitions.Add(ca0)
            g_acts.ColumnDefinitions.Add(ca1)

            btn_ins = WpfButton()
            btn_ins.Style = self.FindResource("SecondaryCta")
            btn_ins.Content = u"Inserir"
            btn_ins.FontSize = 11
            btn_ins.FontWeight = WpfFontWeights.SemiBold
            btn_ins.Padding = WpfThickness(6, 5, 6, 5)
            btn_ins.Margin = WpfThickness(0, 0, 4, 0)
            btn_ins.Cursor = WpfCursors.Hand
            btn_ins.Background = SolidColorBrush(WpfColor.FromRgb(Byte(15), Byte(23), Byte(42)))
            btn_ins.Foreground = SolidColorBrush(WpfColor.FromRgb(Byte(255), Byte(255), Byte(255)))
            def _make_ins_cb(item_ref):
                return lambda s, e: self._disparar_acao("inserir", item_ref)
            btn_ins.Click += _make_ins_cb(it)
            WpfGrid.SetColumn(btn_ins, 0)
            g_acts.Children.Add(btn_ins)

            btn_edt = WpfButton()
            btn_edt.Style = self.FindResource("SecondaryCta")
            btn_edt.Content = u"Editar"
            btn_edt.FontSize = 11
            btn_edt.Padding = WpfThickness(6, 5, 6, 5)
            btn_edt.Margin = WpfThickness(4, 0, 0, 0)
            btn_edt.Cursor = WpfCursors.Hand
            btn_edt.Background = SolidColorBrush(WpfColor.FromRgb(Byte(255), Byte(255), Byte(255)))
            btn_edt.Foreground = SolidColorBrush(WpfColor.FromRgb(Byte(15), Byte(23), Byte(42)))
            btn_edt.BorderBrush = SolidColorBrush(WpfColor.FromRgb(Byte(203), Byte(213), Byte(225)))
            btn_edt.BorderThickness = WpfThickness(1)
            def _make_edt_cb(item_ref):
                return lambda s, e: self._disparar_acao("editar", item_ref)
            btn_edt.Click += _make_edt_cb(it)
            WpfGrid.SetColumn(btn_edt, 1)
            g_acts.Children.Add(btn_edt)

            st.Children.Add(g_acts)
            card.Child = st
            self.pnl_cards.Children.Add(card)

        self._atualizar_barra_selecao()

    def _atualizar_grade_online(self):
        busca_norm = _norm_ascii(self.tb_busca.Text)
        visiveis = []
        for entry in (self._itens_online or []):
            it = entry.get("item") or {}
            st = entry.get("status")
            if self._colecao == "desatualizadas" and st != u"desatualizado":
                continue
            elif self._colecao in ("blocos", "esquadrias", "nichos") and it.get("origem") != self._colecao:
                continue
            if self._categoria and unicode(it.get("categoria") or u"").lower() != self._categoria.lower():
                continue
            if self._tipo_produto and unicode(it.get("tipo_produto") or u"").lower() != self._tipo_produto.lower():
                continue
            if busca_norm:
                blob = _norm_ascii(u" ".join([
                    unicode(it.get("titulo") or u""),
                    unicode(it.get("categoria") or u""),
                    unicode(it.get("tipo_produto") or u""),
                    unicode(it.get("dimensoes") or u""),
                ]))
                if busca_norm not in blob:
                    continue
            visiveis.append(entry)

        self.lbl_contagem.Text = u"%d online" % len(visiveis)
        self.pnl_cards.Children.Clear()
        self.brd_vazio.Visibility = WpfVisibility.Collapsed if visiveis else WpfVisibility.Visible
        if not visiveis:
            if self._erro_online:
                self.lbl_vazio_titulo.Text = u"Não foi possível carregar o Catálogo Online."
                self.lbl_vazio_sub.Text = self._erro_online
            else:
                self.lbl_vazio_titulo.Text = u"Nenhuma família publicada no Catálogo Online ainda."
                self.lbl_vazio_sub.Text = u"Quando novas famílias forem publicadas com revisão de versão, aparecerão aqui para download sob demanda."
        self.btn_abrir_editor.Visibility = WpfVisibility.Collapsed
        self.btn_abrir_pasta.Visibility = WpfVisibility.Collapsed
        self.btn_excluir_rfa.Visibility = WpfVisibility.Collapsed
        self.lbl_selecionado_info.Text = u"Catálogo Online (somente leitura) · Download verificado por SHA-256."

        w_card = max(168.0, min(255.0, float(self._card_largura)))
        h_thumb = w_card * 0.66
        for entry in visiveis:
            it = entry.get("item") or {}
            st = entry.get("status")
            b_txt, b_fg, b_bg, b_bd = _badge_status_online(st, it)

            card = WpfBorder()
            card.Width = w_card
            card.Margin = WpfThickness(0, 0, 12, 12)
            card.Padding = WpfThickness(8)
            card.Background = SolidColorBrush(WpfColor.FromRgb(Byte(255), Byte(255), Byte(255)))
            card.BorderBrush = SolidColorBrush(WpfColor.FromRgb(Byte(226), Byte(232), Byte(240)))
            card.BorderThickness = WpfThickness(1)
            card.CornerRadius = WpfCornerRadius(8)

            sp = WpfStackPanel()
            thumb_brd = WpfBorder()
            thumb_brd.Height = h_thumb
            thumb_brd.Background = SolidColorBrush(WpfColor.FromRgb(Byte(241), Byte(245), Byte(249)))
            thumb_brd.CornerRadius = WpfCornerRadius(5)
            thumb_brd.Margin = WpfThickness(0, 0, 0, 8)
            thumb_brd.ClipToBounds = True
            g_th = WpfGrid()
            thumb_p = _obter_caminho_thumb_online(it, falhos=self._thumbs_falhos)
            bmp = _thumb_para_bitmap_wpf(thumb_p)
            if bmp is not None and WpfImage is not None:
                img = WpfImage()
                img.Source = bmp
                img.Stretch = WpfStretch.Uniform
                g_th.Children.Add(img)
            else:
                tb_ph = WpfTextBlock()
                tb_ph.Text = u"NICHO" if it.get("origem") == "nichos" else (u"ESQ" if it.get("origem") == "esquadrias" else u"3D")
                tb_ph.FontSize = 18
                tb_ph.FontWeight = WpfFontWeights.Bold
                tb_ph.Foreground = SolidColorBrush(WpfColor.FromRgb(Byte(148), Byte(163), Byte(184)))
                tb_ph.HorizontalAlignment = WpfHAlign.Center
                tb_ph.VerticalAlignment = WpfVAlign.Center
                g_th.Children.Add(tb_ph)

            brd_st = WpfBorder()
            brd_st.Background = SolidColorBrush(WpfColor.FromRgb(Byte(b_bg[0]), Byte(b_bg[1]), Byte(b_bg[2])))
            brd_st.BorderBrush = SolidColorBrush(WpfColor.FromRgb(Byte(b_bd[0]), Byte(b_bd[1]), Byte(b_bd[2])))
            brd_st.BorderThickness = WpfThickness(1)
            brd_st.CornerRadius = WpfCornerRadius(4)
            brd_st.Padding = WpfThickness(5, 2, 5, 2)
            brd_st.HorizontalAlignment = WpfHAlign.Left
            brd_st.VerticalAlignment = WpfVAlign.Top
            brd_st.Margin = WpfThickness(5, 5, 0, 0)
            tb_st = WpfTextBlock()
            tb_st.Text = b_txt
            tb_st.FontSize = 9.0
            tb_st.FontWeight = WpfFontWeights.Bold
            tb_st.Foreground = SolidColorBrush(WpfColor.FromRgb(Byte(b_fg[0]), Byte(b_fg[1]), Byte(b_fg[2])))
            brd_st.Child = tb_st
            g_th.Children.Add(brd_st)
            thumb_brd.Child = g_th
            sp.Children.Add(thumb_brd)

            tb_tit = WpfTextBlock()
            tb_tit.Text = unicode(it.get("titulo") or it.get("nome_arquivo"))
            tb_tit.FontSize = 12
            tb_tit.FontWeight = WpfFontWeights.SemiBold
            tb_tit.Foreground = SolidColorBrush(WpfColor.FromRgb(Byte(15), Byte(23), Byte(42)))
            tb_tit.TextTrimming = WpfTextTrimming.CharacterEllipsis
            sp.Children.Add(tb_tit)

            tb_sub = WpfTextBlock()
            tb_sub.Text = u"v%s · %s" % (it.get("versao"), it.get("dimensoes") or it.get("categoria"))
            tb_sub.FontSize = 10
            tb_sub.Foreground = SolidColorBrush(WpfColor.FromRgb(Byte(100), Byte(116), Byte(139)))
            tb_sub.Margin = WpfThickness(0, 2, 0, 8)
            sp.Children.Add(tb_sub)

            btn_act = WpfButton()
            btn_act.Style = self.FindResource("SecondaryCta")
            btn_act.FontSize = 11
            btn_act.Padding = WpfThickness(6, 5, 6, 5)
            btn_act.Cursor = WpfCursors.Hand
            if st == u"incompativel_revit":
                btn_act.Content = u"Requer Revit %s+" % it.get("revit_min", 2022)
                btn_act.IsEnabled = False
            elif st == u"atualizado":
                btn_act.Content = u"Inserir"
                btn_act.Background = SolidColorBrush(WpfColor.FromRgb(Byte(15), Byte(23), Byte(42)))
                btn_act.Foreground = SolidColorBrush(WpfColor.FromRgb(Byte(255), Byte(255), Byte(255)))
                cam_loc = entry.get("caminho_local")
                def _make_ins_on(cpath, iref):
                    return lambda s, e: self._disparar_acao("inserir", {"caminho_rfa": cpath, "origem": iref.get("origem"), "titulo": iref.get("titulo")})
                btn_act.Click += _make_ins_on(cam_loc, it)
            else:
                btn_act.Content = u"Atualizar" if st == u"desatualizado" else (u"Resolver conflito" if st == u"conflito_local" else u"Baixar")
                btn_act.Background = SolidColorBrush(WpfColor.FromRgb(Byte(2), Byte(132), Byte(199)))
                btn_act.Foreground = SolidColorBrush(WpfColor.FromRgb(Byte(255), Byte(255), Byte(255)))
                def _make_dl_cb(eref):
                    return lambda s, e: self._on_baixar_online(eref)
                btn_act.Click += _make_dl_cb(entry)
            sp.Children.Add(btn_act)
            card.Child = sp
            self.pnl_cards.Children.Add(card)

    def _on_toggle_fav(self, caminho_rfa):
        alternar_favorito_catalogo(caminho_rfa)
        self._recarregar_catalogo()

    def _on_selecionar_card(self, chave_it):
        self._selecionado_chave = chave_it
        self._atualizar_grade()


class _FamLoadOptsBib(IFamilyLoadOptions if IFamilyLoadOptions is not None else object):
    """Sobrescreve valores de parametros da familia homonima (como a UI).

    Registra as chamadas em ``chamadas``: no reload de homonima o Revit
    2021 pode devolver False E deixar o out-param Family vazio, mesmo
    tendo recarregado com sobrescrita; a chamada a OnFamilyFound e a
    evidencia de que a recarga foi aceita.
    """

    def _registrar(self, nome):
        try:
            self.chamadas.append(nome)
        except Exception:
            try:
                self.chamadas = [nome]
            except Exception:
                pass

    def OnFamilyFound(self, familyInUse, overwriteParameterValues):
        self._registrar("OnFamilyFound")
        overwriteParameterValues.Value = True
        return True

    def OnSharedFamilyFound(self, sharedFamily, familyInUse, source, overwriteParameterValues):
        self._registrar("OnSharedFamilyFound")
        if FamilySource is not None:
            try:
                source.Value = FamilySource.Family
            except Exception:
                pass
        overwriteParameterValues.Value = True
        return True


def _familia_apos_load(doc, caminho, fam, opts, diagnostico=None):
    """Resolve a Family apos LoadFamily, inclusive reload de homonima.

    Sucesso nao e o retorno booleano (False = ja estava carregada) nem
    necessariamente o out-param (pode vir vazio no reload). Com o
    .rfa alterado, OnFamilyFound aceita a sobrescrita; com o .rfa
    inalterado, o Revit nem chama as opcoes e nao faz nada. Nos dois
    casos a familia homonima presente no documento apos a chamada e
    o resultado; quem distingue recarga de "ja presente sem
    alteracao" e carregar_familia_no_documento, pelas chamadas
    registradas nas opcoes. A busca da homonima devolve o elemento
    direto, sem reconstruir ElementId (quebra no Revit 2026).
    """
    if fam is not None:
        return fam
    nome = os.path.splitext(os.path.basename(unicode(caminho or u"")))[0]
    try:
        fam = _familia_elemento_por_nome(doc, nome)
    except Exception as exc:
        if diagnostico is not None:
            diagnostico["excecao_busca_homonima"] = unicode(exc)
        return None
    if diagnostico is not None:
        diagnostico["homonima_depois"] = (
            _resumo_familia(doc, fam) if fam is not None else None)
    return fam


def familia_apos_load(doc, caminho, fam, opts=None):
    """Resolve a Family apos um LoadFamily ja executado (uso externo).

    Mesmo criterio de carregar_familia_no_documento: o retorno
    booleano do LoadFamily nao decide sucesso (False = familia ja
    estava carregada e o .rfa inalterado nem chama as opcoes); vale
    a familia presente no documento apos a chamada.
    """
    return _familia_apos_load(doc, caminho, fam, opts)


def carregar_e_resolver_familia(doc, caminho, opts, fam_ref):
    """LoadFamily + resolucao da familia presente (uso externo).

    Para os geradores (blocos, esquadrias, perfis de acabamento)
    que carregam a familia recem-gerada para posicionar: recarregar
    homonima inalterada devolve False e out-param vazio, mas a
    familia esta no documento e deve ser usada. Devolve a Family
    ou None se ela realmente nao estiver no documento depois.
    """
    doc.LoadFamily(caminho, opts, fam_ref)
    fam = getattr(fam_ref, "Value", None) if fam_ref is not None else None
    return _familia_apos_load(doc, caminho, fam, opts)


def carregar_familia_no_documento(doc, caminho_rfa):
    """Carrega um .rfa no documento sobrescrevendo valores da homonima.

    Mesma semantica do botao Inserir da Biblioteca: opcoes de sobrescrita,
    ativacao de todos os simbolos e marcacao de uso no catalogo — esta
    ultima SOMENTE se o caminho ja pertencer ao catalogo (item cadastrado),
    para nao registrar no catalogo um .rfa avulso carregado via MCP.
    Devolve relatorio serializavel; levanta ValueError/RuntimeError em falha.
    """
    caminho = unicode(caminho_rfa or u"").strip()
    if not caminho or not caminho.lower().endswith(".rfa"):
        raise ValueError(u"Informe um 'caminho_rfa' valido terminando em .rfa.")
    if not os.path.isfile(caminho):
        raise ValueError(u"Arquivo .rfa nao encontrado: " + caminho)
    if doc is None or Transaction is None or Family is None or clr is None:
        raise RuntimeError(u"Revit DB indisponivel fora do Revit.")

    no_catalogo = item_catalogo_por_caminho(caminho) is not None
    nome_presumido = os.path.splitext(os.path.basename(caminho))[0]
    homonima_antes_resumo = familia_por_nome(doc, nome_presumido)
    homonima_antes = homonima_antes_resumo is not None
    # Diagnostico serializavel do LoadFamily, no sucesso e na falha:
    # sem ele, uma recusa nao diz se o Revit chamou as opcoes, se o
    # out-param veio vazio ou se a homonima sumiu do documento.
    diagnostico = {
        "retorno_loadfamily": None,
        "out_param_presente": False,
        "chamadas_opcoes": [],
        "homonima_antes": homonima_antes_resumo,
        "homonima_depois": None,
        "excecao": None,
    }
    fam = None
    tipos_ativados = 0
    with Transaction(doc, u"AutoBIM - Carregar Familia da Biblioteca") as t:
        t.Start()
        fam_ref = clr.Reference[Family]()
        opts = _FamLoadOptsBib()
        try:
            carregado = bool(doc.LoadFamily(caminho, opts, fam_ref))
        except Exception as exc:
            diagnostico["excecao"] = unicode(exc)
            diagnostico["chamadas_opcoes"] = list(
                getattr(opts, "chamadas", None) or [])
            t.RollBack()
            erro = RuntimeError(
                u"O Revit recusou carregar a familia: "
                + os.path.basename(caminho) + u" (" + unicode(exc) + u").")
            erro.diagnostico = diagnostico
            raise erro
        diagnostico["retorno_loadfamily"] = carregado
        diagnostico["out_param_presente"] = fam_ref.Value is not None
        diagnostico["chamadas_opcoes"] = list(
            getattr(opts, "chamadas", None) or [])
        # LoadFamily devolve False quando a familia ja estava carregada
        # e o out-param pode vir vazio no reload; o criterio de
        # sucesso e a familia presente no documento apos a chamada
        # (out-param ou homonima), tenha o Revit chamado as opcoes
        # (recarga com sobrescrita) ou nao (ja presente inalterada).
        fam = _familia_apos_load(
            doc, caminho, fam_ref.Value, opts, diagnostico)
        if fam is None:
            t.RollBack()
            erro = RuntimeError(
                u"O Revit recusou carregar a familia: "
                + os.path.basename(caminho)
                + u". Verifique se a versao do .rfa e compativel com "
                u"este Revit e com a familia ja carregada (recarregar "
                u"um .rfa de versao mais antiga sobre a familia "
                u"atualizada pode ser recusado).")
            erro.diagnostico = diagnostico
            raise erro
        for sid in fam.GetFamilySymbolIds():
            sym = doc.GetElement(sid)
            if sym is None:
                continue
            try:
                if not sym.IsActive:
                    sym.Activate()
                tipos_ativados += 1
            except Exception:
                pass
        resumo = _resumo_familia(doc, fam)
        t.Commit()

    marcou_uso = False
    if no_catalogo:
        marcar_uso_catalogo(caminho)
        marcou_uso = True
    chamadas = list(getattr(opts, "chamadas", None) or [])
    diagnostico["chamadas_opcoes"] = chamadas
    if diagnostico.get("homonima_depois") is None:
        diagnostico["homonima_depois"] = resumo
    # Recarga de verdade so com .rfa alterado (OnFamilyFound chamado
    # aceitando a sobrescrita). Homonima presente e nenhuma chamada
    # as opcoes = ja estava carregada e inalterada, qualquer que
    # seja o retorno booleano (False no 2021, pode variar no 2026).
    recarregada = bool(chamadas)
    sem_alteracao = bool(homonima_antes and not chamadas)
    return {
        "carregada": True,
        "recarregada": recarregada,
        "ja_presente": bool(homonima_antes or chamadas),
        "sem_alteracao": sem_alteracao,
        "sobrescreveu_valores": recarregada,
        "on_family_found": bool(chamadas),
        "diagnostico": diagnostico,
        "caminho_rfa": caminho,
        "familia": resumo,
        "tipos_ativados": tipos_ativados,
        "no_catalogo": no_catalogo,
        "marcou_uso_catalogo": marcou_uso,
    }


def run_biblioteca_autobim():
    _init_ctx()
    win = BibliotecaAutoBIMWindow()
    win.ShowDialog()

    acao = win.acao
    alvo = win.item_alvo
    if not acao:
        return

    if acao == "novo_bloco":
        from Snippets._conversor_blocos import run_conversor_blocos
        run_conversor_blocos()
        return

    if acao == "nova_esquadria":
        from Snippets._esquadrias_gen import run_gerador_esquadrias
        run_gerador_esquadrias()
        return

    if not alvo:
        return
    rfa_path = alvo.get("caminho_rfa")
    if not rfa_path or not os.path.isfile(rfa_path):
        if forms is not None:
            forms.alert(u"Arquivo .rfa não encontrado:\n{}".format(rfa_path), title=u"Biblioteca AutoBIM")
        return

    if acao == "inserir":
        loaded_sym = None
        with Transaction(doc, u"AutoBIM - Carregar Família da Biblioteca") as t:
            t.Start()
            fam_ref = clr.Reference[Family]()
            opts = _FamLoadOptsBib()
            doc.LoadFamily(rfa_path, opts, fam_ref)
            # False = familia ja carregada; out-param pode vir vazio no
            # reload. Sucesso e a familia presente apos a chamada.
            fam = _familia_apos_load(doc, rfa_path, fam_ref.Value, opts)
            if fam is not None:
                for sid in fam.GetFamilySymbolIds():
                    sym = doc.GetElement(sid)
                    if sym is not None:
                        try:
                            if not sym.IsActive:
                                sym.Activate()
                        except Exception:
                            pass
                        if loaded_sym is None:
                            loaded_sym = sym
            t.Commit()
        marcar_uso_catalogo(rfa_path)
        if loaded_sym is not None:
            try:
                uidoc.PromptForFamilyInstancePlacement(loaded_sym)
            except Exception:
                pass
        return

    if acao == "editar":
        receita = alvo.get("receita") or {}
        if alvo.get("origem") == "esquadrias" and receita:
            from Snippets._esquadrias_gen import run_gerador_esquadrias
            run_gerador_esquadrias(prefs_override=receita)
            return
        if alvo.get("origem") == "blocos" and receita.get("arquivo_origem") and os.path.isfile(receita.get("arquivo_origem")):
            from Snippets._conversor_blocos import run_conversor_blocos
            run_conversor_blocos(arquivo_inicial=receita.get("arquivo_origem"), prefs_override=receita)
            return
        # Fallback: abre o .rfa diretamente no Editor de Familias do Revit
        uidoc.Application.OpenAndActivateDocument(rfa_path)
        return

    if acao == "abrir_editor":
        uidoc.Application.OpenAndActivateDocument(rfa_path)
