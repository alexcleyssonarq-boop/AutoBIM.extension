#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Servidor MCP experimental (CPython 3) que faz ponte com as rotas pyRevit Routes do AutoBIM."""

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_ROUTES_URL = "http://127.0.0.1:48884/autobim"
DEFAULT_TIMEOUT = 10.0
ROUTES_HINT = "Abra o Revit e habilite pyRevit > Settings > Routes > Enable Routes Server (porta 48884)."
REGISTERED_TOOLS = (
    "autobim_health",
    "autobim_catalog",
    "autobim_biblioteca",
    "autobim_model_summary",
    "autobim_esquadrias_modelos",
    "autobim_materiais_receitas",
    "autobim_criar_material",
    "autobim_biblioteca_escanear",
    "autobim_biblioteca_carregar",
    "autobim_afastar_bolhas",
    "autobim_resetar_graficos",
    "autobim_diagnostico_modelo",
    "autobim_acabamentos_ambientes",
    "autobim_calcular_rampa",
    "autobim_previa_cortes_revestimento",
    "autobim_memorial_pdf",
    "autobim_acao_previa",
    "autobim_acao_executar",
)


def obter_base_url():
    return os.environ.get("AUTOBIM_ROUTES_URL", DEFAULT_ROUTES_URL).rstrip("/")


def obter_timeout():
    bruto = os.environ.get("AUTOBIM_ROUTES_TIMEOUT")
    if not bruto:
        return DEFAULT_TIMEOUT
    try:
        return float(bruto)
    except ValueError:
        return DEFAULT_TIMEOUT


def _executar_requisicao(req, timeout):
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            corpo = resp.read().decode("utf-8", errors="replace")
            return json.loads(corpo) if corpo else {}
    except urllib.error.HTTPError as exc:
        detalhe = ""
        try:
            detalhe = exc.read().decode("utf-8", errors="replace")
        except Exception:
            detalhe = str(exc)
        return {
            "ok": False,
            "status_code": getattr(exc, "code", None),
            "error": detalhe or str(exc),
            "hint": ROUTES_HINT,
        }
    except (urllib.error.URLError, OSError, ValueError) as exc:
        return {
            "ok": False,
            "error": str(exc),
            "hint": ROUTES_HINT,
        }


def consultar_rota(path, params=None, base_url=None, timeout=None):
    """Executa GET na rota do pyRevit Routes e devolve o JSON decodificado."""
    raiz = (base_url if base_url is not None else obter_base_url()).rstrip("/")
    sufixo = path if path.startswith("/") else "/" + path
    url = raiz + sufixo

    if params:
        filtrados = {k: v for k, v in params.items() if v is not None and v != ""}
        if filtrados:
            url = url + "?" + urllib.parse.urlencode(filtrados)

    req = urllib.request.Request(url, headers={"Accept": "application/json"}, method="GET")
    tempo = obter_timeout() if timeout is None else timeout
    return _executar_requisicao(req, tempo)


def enviar_rota(path, payload=None, method="POST", base_url=None, timeout=None):
    """Envia requisicao JSON (POST por padrao) para uma rota do pyRevit Routes."""
    raiz = (base_url if base_url is not None else obter_base_url()).rstrip("/")
    sufixo = path if path.startswith("/") else "/" + path
    url = raiz + sufixo

    corpo = json.dumps(payload if payload is not None else {}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=corpo,
        headers={
            "Accept": "application/json",
            "Content-Type": "application/json; charset=utf-8",
        },
        method=method,
    )
    tempo = obter_timeout() if timeout is None else timeout
    return _executar_requisicao(req, tempo)


def criar_servidor():
    """Instancia e configura o servidor MCPServer (mcp 2.x) do AutoBIM."""
    from mcp.server.mcpserver import MCPServer

    mcp = MCPServer("autobim-revit")

    @mcp.tool()
    def autobim_health():
        """Verifica se o servidor pyRevit Routes do AutoBIM esta ativo e conectado a um modelo."""
        return consultar_rota("/health")

    @mcp.tool()
    def autobim_catalog():
        """Lista os endpoints HTTP e capacidades expostas pelo AutoBIM."""
        return consultar_rota("/catalog")

    @mcp.tool()
    def autobim_biblioteca(filtro="", origem=""):
        """Consulta familias cadastradas na Biblioteca AutoBIM com filtros opcionais."""
        return consultar_rota("/biblioteca", params={"filtro": filtro, "origem": origem})

    @mcp.tool()
    def autobim_model_summary():
        """Retorna resumo e contagem basica de elementos do modelo ativo no Revit."""
        return consultar_rota("/model/summary")

    @mcp.tool()
    def autobim_esquadrias_modelos():
        """Lista todos os modelos de portas e janelas do Gerador de Esquadrias."""
        return consultar_rota("/esquadrias/modelos")

    @mcp.tool()
    def autobim_materiais_receitas():
        """Lista materiais AutoBIM com receita JSON salvos no modelo ativo."""
        return consultar_rota("/materiais/receitas")

    @mcp.tool()
    def autobim_criar_material(
        nome_material,
        padrao="alinhado",
        largura_mm=600.0,
        altura_mm=600.0,
        junta_h_mm=2.0,
        cor_hex="#D6D1C7",
        cor_rejunte_hex="#8C8A86",
        borda="reta",
        efeito_parede="liso",
        acabamento="Acetinado",
    ):
        """Gera a PREVIA de criar/atualizar material PBR (nao escreve no modelo).

        Mostre a previa ao usuario e, com a aprovacao dele, execute com
        autobim_acao_executar(previa_id). Escrita direta e recusada.
        """
        payload = {
            "nome_material": nome_material,
            "padrao": padrao,
            "largura_mm": largura_mm,
            "altura_mm": altura_mm,
            "junta_h_mm": junta_h_mm,
            "cor_hex": cor_hex,
            "cor_rejunte_hex": cor_rejunte_hex,
            "borda": borda,
            "efeito_parede": efeito_parede,
            "acabamento": acabamento,
        }
        return enviar_rota("/acoes/previa", payload={"acao": "criar_material", "parametros": payload})

    @mcp.tool()
    def autobim_biblioteca_escanear():
        """Consulta somente leitura: reescaneia familias geradas em memoria.

        Nao grava o catalogo nem altera o modelo; nao exige previa.
        """
        return enviar_rota("/biblioteca/escanear", payload={})

    @mcp.tool()
    def autobim_biblioteca_carregar(caminho_rfa):
        """Gera a PREVIA de carregar uma familia .rfa (nao escreve no modelo).

        A previa declara se ja existe familia homonima (valores serao
        sobrescritos). Mostre ao usuario e, com a aprovacao dele, execute
        com autobim_acao_executar(previa_id). Escrita direta e recusada.
        """
        return enviar_rota(
            "/acoes/previa",
            payload={"acao": "biblioteca_carregar",
                     "parametros": {"caminho_rfa": caminho_rfa}},
        )

    @mcp.tool()
    def autobim_afastar_bolhas(dist_min_mm=7.5, recuo_mm=10.0, lado_bolha=0, modo_reset=False, view_id=None):
        """Gera a PREVIA de afastar/realinhar bolhas de nivel (nao escreve).

        view_id opcional indica o corte/elevacao alvo; sem ele, vale a
        vista ativa. Mostre a previa ao usuario e, com a aprovacao
        dele, execute com autobim_acao_executar(previa_id). Escrita
        direta e recusada.
        """
        payload = {
            "dist_min_mm": dist_min_mm,
            "recuo_mm": recuo_mm,
            "lado_bolha": lado_bolha,
            "modo_reset": modo_reset,
        }
        if view_id is not None:
            payload["view_id"] = view_id
        return enviar_rota(
            "/acoes/previa",
            payload={"acao": "afastar_bolhas", "parametros": payload},
        )

    @mcp.tool()
    def autobim_resetar_graficos():
        """Gera a PREVIA de limpar overrides graficos da vista ativa (nao escreve).

        Mostre a previa ao usuario e, com a aprovacao dele, execute com
        autobim_acao_executar(previa_id). Escrita direta e recusada.
        """
        return enviar_rota("/acoes/previa", payload={"acao": "resetar_graficos", "parametros": {}})

    @mcp.tool()
    def autobim_diagnostico_modelo():
        """Retorna diagnostico somente leitura do modelo (CADs, ambientes vazios, vistas soltas, grupos, familias pesadas e avisos repetidos)."""
        return consultar_rota("/diagnostico")

    @mcp.tool()
    def autobim_acabamentos_ambientes(limite=25):
        """Inspeciona receitas de acabamentos (piso, forro, revestimento e rodape) dos ambientes."""
        return consultar_rota("/acabamentos/ambientes", params={"limite": limite})

    @mcp.tool()
    def autobim_calcular_rampa(
        desnivel_cm=80.0,
        inclinacao_pct=8.33,
        largura_cm=120.0,
        patamar_cm=120.0,
        tracado="reta",
        giro="esquerda",
        regra="obra_nova",
        reforma_excepcional=False,
    ):
        """Verifica as dimensoes da rampa (NBR 9050:2020, Tabelas 4 e 5).

        Ative reforma_excepcional apenas apos esgotar as solucoes da Tabela 4.
        """
        params = {
            "desnivel_cm": desnivel_cm,
            "inclinacao_pct": inclinacao_pct,
            "largura_cm": largura_cm,
            "patamar_cm": patamar_cm,
            "tracado": tracado,
            "giro": giro,
            "regra": regra,
            "reforma_excepcional": reforma_excepcional,
        }
        return consultar_rota("/rampas/calcular", params=params)

    @mcp.tool()
    def autobim_previa_cortes_revestimento(max_esp_cm=6.0, tol_dist_cm=3.0):
        """Retorna previa somente leitura dos pares hospedeira x revestimento/gesso pendentes de corte."""
        return consultar_rota(
            "/revestimentos/cortes-previa",
            params={"max_esp_cm": max_esp_cm, "tol_dist_cm": tol_dist_cm},
        )


    @mcp.tool()
    def autobim_memorial_pdf(caminho, conferir=False):
        """Extrai receitas de memorial em PDF/TXT/MD (somente leitura).

        Com conferir=True, compara com os ambientes do modelo ativo e lista
        divergencias; a correcao continua na acao segura correcao_memorial
        via autobim_acao_previa/autobim_acao_executar. PDF escaneado sem
        camada de texto retorna erro legivel (sem OCR).
        """
        return consultar_rota(
            "/memorial/pdf",
            params={"caminho": caminho, "conferir": "1" if conferir else "0"},
        )

    @mcp.tool()
    def autobim_acao_previa(acao, parametros=None):
        """Planeja uma acao de escrita SEM alterar o modelo e devolve a previa.

        Acoes: limpeza_diagnostico, cortes_revestimento, vinculo_sinapi,
        resetar_graficos, criar_material, biblioteca_carregar,
        afastar_bolhas, clonar_acabamentos, correcao_memorial (detalhes e
        parametros no
        autobim_catalog, campo acoes_seguras). A previa traz itens afetados
        (antes -> depois) e um previa_id de uso unico que expira em 5 min.
        Mostre a previa ao usuario; so execute apos a aprovacao explicita dele.
        """
        return enviar_rota(
            "/acoes/previa",
            payload={"acao": acao, "parametros": parametros or {}},
        )

    @mcp.tool()
    def autobim_acao_executar(previa_id):
        """Executa uma previa APROVADA pelo usuario (token de uso unico).

        So chame depois de mostrar a previa e receber aprovacao explicita.
        O AutoBIM revalida token, documento e estado do modelo; se algo
        mudou desde a previa, recusa e exige nova previa.
        """
        return enviar_rota(
            "/acoes/executar",
            payload={"previa_id": previa_id, "confirmar": True},
        )

    return mcp


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Servidor MCP bridge experimental para o AutoBIM via pyRevit Routes."
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Valida importacao do MCP, exibe URL e ferramentas registradas e encerra.",
    )
    args = parser.parse_args(argv)

    mcp = criar_servidor()

    if args.check:
        print("server: {0}".format(getattr(mcp, "name", "autobim-revit")))
        print("routes_url: {0}".format(obter_base_url()))
        print("tools: {0}".format(", ".join(REGISTERED_TOOLS)))
        return 0

    mcp.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
