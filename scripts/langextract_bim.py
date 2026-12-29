#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Extrator estruturado de documentos BIM/Arquitetura com google/langextract.

Executa em CPython 3 (.venv) para extrair dados estruturados com rastreabilidade
de fonte a partir de memoriais descritivos, cadernos de encargos e normas NBR.
"""

import argparse
import json
import os
import sys
import textwrap


PRESETS = {
    "acabamentos": {
        "description": "Extrai ambientes, pisos, paredes, forros, rodapes e soleiras de memoriais descritivos.",
        "prompt": textwrap.dedent("""
            Extraia do memorial descritivo os ambientes e seus respectivos acabamentos
            (piso, parede, forro, rodape, soleira, peitoril ou revestimento).
            Use exatamente o trecho do texto original em extraction_text (sem parafrasear).
            Preencha attributes com ambiente, elemento, material, dimensoes e observacoes quando presentes.
        """).strip(),
        "examples": [
            {
                "text": "Sala de Estar: piso em porcelanato acetinado 90x90 cm com rodape embutido de 10 cm e forro de gesso acartonado com tabica de 2 cm.",
                "extractions": [
                    {
                        "class": "acabamento",
                        "text": "piso em porcelanato acetinado 90x90 cm",
                        "attributes": {
                            "ambiente": "Sala de Estar",
                            "elemento": "piso",
                            "material": "porcelanato acetinado",
                            "dimensoes": "90x90 cm",
                        },
                    },
                    {
                        "class": "acabamento",
                        "text": "rodape embutido de 10 cm",
                        "attributes": {
                            "ambiente": "Sala de Estar",
                            "elemento": "rodape",
                            "tipo": "embutido",
                            "altura": "10 cm",
                        },
                    },
                    {
                        "class": "acabamento",
                        "text": "forro de gesso acartonado com tabica de 2 cm",
                        "attributes": {
                            "ambiente": "Sala de Estar",
                            "elemento": "forro",
                            "material": "gesso acartonado",
                            "detalhe": "tabica de 2 cm",
                        },
                    },
                ],
            }
        ],
    },
    "esquadrias": {
        "description": "Extrai portas, janelas, tipologias, dimensoes, peitoris, materiais e ferragens.",
        "prompt": textwrap.dedent("""
            Extraia todas as esquadrias (portas e janelas) mencionadas no texto.
            Use exatamente o trecho original em extraction_text.
            Preencha attributes com codigo, categoria (porta/janela), tipologia, largura, altura,
            peitoril, material e acabamento quando disponiveis.
        """).strip(),
        "examples": [
            {
                "text": "J01: janela de correr 2 folhas em aluminio anodizado preto, 1,50 x 1,20 m, peitoril 1,00 m, vidro temperado 8 mm.",
                "extractions": [
                    {
                        "class": "esquadria",
                        "text": "J01: janela de correr 2 folhas em aluminio anodizado preto, 1,50 x 1,20 m, peitoril 1,00 m, vidro temperado 8 mm",
                        "attributes": {
                            "codigo": "J01",
                            "categoria": "janela",
                            "tipologia": "correr 2 folhas",
                            "material": "aluminio anodizado preto",
                            "largura": "1,50 m",
                            "altura": "1,20 m",
                            "peitoril": "1,00 m",
                            "vidro": "temperado 8 mm",
                        },
                    }
                ],
            }
        ],
    },
    "normas": {
        "description": "Extrai requisitos tecnicos, limites numericos e referencias de normas NBR/municipais.",
        "prompt": textwrap.dedent("""
            Extraia requisitos tecnicos, parametros numericos obrigatorios e citacoes normativas
            (ex.: NBR 9050, NBR 9077, codigo de obras).
            Use exatamente o trecho original em extraction_text.
            Preencha attributes com norma, parametro, valor_minimo, valor_maximo e condicao quando aplicavel.
        """).strip(),
        "examples": [
            {
                "text": "Conforme NBR 9050, o corrimao deve ser instalado a alturas de 0,92 m e 0,70 m do piso acabado, com afastamento minimo de 40 mm da parede.",
                "extractions": [
                    {
                        "class": "requisito_normativo",
                        "text": "corrimao deve ser instalado a alturas de 0,92 m e 0,70 m do piso acabado",
                        "attributes": {
                            "norma": "NBR 9050",
                            "parametro": "altura_corrimao",
                            "valores": "0,92 m e 0,70 m",
                        },
                    },
                    {
                        "class": "requisito_normativo",
                        "text": "afastamento minimo de 40 mm da parede",
                        "attributes": {
                            "norma": "NBR 9050",
                            "parametro": "afastamento_parede",
                            "valor_minimo": "40 mm",
                        },
                    },
                ],
            }
        ],
    },
}


def build_examples(preset_name):
    import langextract as lx

    preset = PRESETS[preset_name]
    result = []
    for ex in preset["examples"]:
        extractions = [
            lx.data.Extraction(
                extraction_class=item["class"],
                extraction_text=item["text"],
                attributes=item.get("attributes") or {},
            )
            for item in ex["extractions"]
        ]
        result.append(lx.data.ExampleData(text=ex["text"], extractions=extractions))
    return result


def serialize_result(annotated_doc):
    items = []
    for ext in getattr(annotated_doc, "extractions", []) or []:
        interval = getattr(ext, "char_interval", None)
        items.append(
            {
                "class": getattr(ext, "extraction_class", None),
                "text": getattr(ext, "extraction_text", None),
                "attributes": getattr(ext, "attributes", None) or {},
                "char_interval": {
                    "start": getattr(interval, "start_pos", None),
                    "end": getattr(interval, "end_pos", None),
                }
                if interval is not None
                else None,
            }
        )
    return {
        "document_id": getattr(annotated_doc, "document_id", None),
        "extractions_count": len(items),
        "extractions": items,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Extrai dados estruturados de textos/memoriais BIM usando google/langextract."
    )
    parser.add_argument(
        "--preset",
        choices=sorted(PRESETS.keys()),
        default="acabamentos",
        help="Preset de extracao BIM (padrao: acabamentos).",
    )
    parser.add_argument(
        "--list-presets",
        action="store_true",
        help="Lista os presets disponiveis e encerra.",
    )
    parser.add_argument(
        "--input",
        help="Caminho de arquivo texto/markdown de entrada (UTF-8).",
    )
    parser.add_argument(
        "--text",
        help="Texto direto para extracao (alternativa a --input).",
    )
    parser.add_argument(
        "--prompt",
        help="Sobrescreve a descricao do prompt do preset.",
    )
    parser.add_argument(
        "--model",
        default="gemini-2.5-flash",
        help="Modelo usado pelo langextract (padrao: gemini-2.5-flash).",
    )
    parser.add_argument(
        "--output",
        help="Arquivo JSON de saida (se omitido, imprime no stdout).",
    )
    parser.add_argument(
        "--html",
        help="Opcional: caminho para salvar visualizacao HTML interativa com trechos destacados.",
    )
    args = parser.parse_args(argv)

    if args.list_presets:
        for key in sorted(PRESETS.keys()):
            print("{0}: {1}".format(key, PRESETS[key]["description"]))
        return 0

    if not args.input and not args.text:
        parser.error("Informe --input <arquivo> ou --text <conteudo>.")

    if args.input:
        with open(args.input, "r", encoding="utf-8") as fh:
            source_text = fh.read()
    else:
        source_text = args.text

    api_key = os.environ.get("LANGEXTRACT_API_KEY") or os.environ.get("GEMINI_API_KEY")
    if not api_key:
        sys.stderr.write(
            "Erro: defina a variavel de ambiente LANGEXTRACT_API_KEY ou GEMINI_API_KEY.\n"
        )
        return 2

    import langextract as lx

    prompt_desc = args.prompt or PRESETS[args.preset]["prompt"]
    examples = build_examples(args.preset)

    annotated = lx.extract(
        text_or_documents=source_text,
        prompt_description=prompt_desc,
        examples=examples,
        model_id=args.model,
        api_key=api_key,
    )

    payload = serialize_result(annotated)
    serialized = json.dumps(payload, ensure_ascii=False, indent=2)

    if args.output:
        with open(args.output, "w", encoding="utf-8") as out_fh:
            out_fh.write(serialized + "\n")
    else:
        print(serialized)

    if args.html:
        jsonl_path = args.html + ".jsonl"
        lx.io.save_annotated_documents([annotated], output_name=os.path.basename(jsonl_path), output_dir=os.path.dirname(os.path.abspath(jsonl_path)))
        html_content = lx.visualize(jsonl_path)
        html_str = html_content.data if hasattr(html_content, "data") else str(html_content)
        with open(args.html, "w", encoding="utf-8") as html_fh:
            html_fh.write(html_str)

    return 0


if __name__ == "__main__":
    sys.exit(main())
