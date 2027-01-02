# -*- coding: utf-8 -*-
"""Salvamento seguro de familias .rfa entre versoes diferentes do Revit.

Salva primeiro em pasta temporaria vazia (onde o destino ainda nao existe) para
impedir que o Revit tente inspecionar/fazer backup de um .rfa salvo em versao
posterior ao sobrescrever (ex.: 2026 -> 2021), fecha o documento e substitui o
arquivo final no disco.

Compativel com IronPython 2.7 (Revit 2021-2027) e CPython 3 (testes).
"""

import os
import shutil
import tempfile

try:
    unicode
except NameError:
    unicode = str


def _substituir_arquivo(staging, out_path):
    """Substitui out_path por staging de forma segura em CPython 3 e IronPython 2.7."""
    replace_fn = getattr(os, "replace", None)
    if replace_fn is not None:
        replace_fn(staging, out_path)
        return

    bak = out_path + u".autobim_bak"
    criou_bak = False
    try:
        if os.path.exists(bak):
            os.remove(bak)
        if os.path.exists(out_path):
            os.rename(out_path, bak)
            criou_bak = True
        os.rename(staging, out_path)
        if criou_bak and os.path.exists(bak):
            try:
                os.remove(bak)
            except Exception:
                pass
    except Exception:
        if criou_bak and not os.path.exists(out_path) and os.path.exists(bak):
            try:
                os.rename(bak, out_path)
            except Exception:
                pass
        raise


def salvar_e_fechar_familia_seguro(fdoc, out_path, save_as_options_cls=None):
    """Salva fdoc em pasta temporaria vazia, fecha fdoc e substitui out_path.

    Se SaveAs falhar, o arquivo out_path existente permanece intacto.
    Sempre tenta fechar fdoc e limpar arquivos/pastas temporarias.
    """
    pasta_destino = os.path.dirname(out_path)
    if pasta_destino and not os.path.isdir(pasta_destino):
        os.makedirs(pasta_destino)

    opts_cls = save_as_options_cls
    if opts_cls is None:
        from Autodesk.Revit.DB import SaveAsOptions
        opts_cls = SaveAsOptions

    tmp_dir = tempfile.mkdtemp(prefix=u"autobim_rfa_")
    tmp_rfa = os.path.join(tmp_dir, os.path.basename(out_path))
    staging = out_path + u".autobim_tmp"
    fdoc_fechado = False
    try:
        opts = opts_cls()
        opts.OverwriteExistingFile = True
        fdoc.SaveAs(tmp_rfa, opts)

        fdoc.Close(False)
        fdoc_fechado = True

        shutil.copy2(tmp_rfa, staging)
        _substituir_arquivo(staging, out_path)
    finally:
        if not fdoc_fechado:
            try:
                fdoc.Close(False)
            except Exception:
                pass
        if os.path.exists(staging):
            try:
                os.remove(staging)
            except Exception:
                pass
        try:
            shutil.rmtree(tmp_dir, ignore_errors=True)
        except Exception:
            pass
