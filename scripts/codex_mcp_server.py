#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Servidor MCP bridge (CPython 3) para delegar tarefas e revisoes ao Codex CLI (0.180.0)."""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile

DEFAULT_CODEX_BIN = os.environ.get("CODEX_CLI_BIN", r"C:\Users\Alex\AppData\Roaming\npm\codex.cmd")
DEFAULT_CWD = os.environ.get("CODEX_DEFAULT_CWD", r"G:\Downloads\AutoBIM.extension")
DEFAULT_TIMEOUT = 300
ALLOWED_SANDBOXES = ("read-only", "workspace-write")
REGISTERED_TOOLS = (
    "codex_version",
    "codex_ask",
    "codex_review",
)


def resolver_codex_bin(codex_bin=None):
    if codex_bin:
        return codex_bin
    env_bin = os.environ.get("CODEX_CLI_BIN")
    if env_bin:
        return env_bin
    encontrado = shutil.which("codex.cmd") or shutil.which("codex")
    if encontrado:
        return encontrado
    return DEFAULT_CODEX_BIN


def resolver_cwd(cwd=None):
    if cwd:
        return cwd
    return os.environ.get("CODEX_DEFAULT_CWD", DEFAULT_CWD)


def _truncar_texto(texto, limite=4000):
    bruto = (texto or "").strip()
    if len(bruto) <= limite:
        return bruto
    return bruto[:limite] + "\n...[truncado]"


def executar_codex_version(codex_bin=None, timeout=30):
    """Consulta a versao instalada do Codex CLI."""
    bin_path = resolver_codex_bin(codex_bin)
    try:
        proc = subprocess.run(
            [bin_path, "--version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
        return {
            "ok": proc.returncode == 0,
            "version": (proc.stdout or proc.stderr or "").strip(),
            "binary": bin_path,
        }
    except Exception as exc:
        return {
            "ok": False,
            "error": str(exc),
            "binary": bin_path,
        }


def executar_codex_ask(prompt, cwd=None, model="", sandbox="read-only", timeout=None, codex_bin=None):
    """Executa uma tarefa ou pergunta nao-interativa via `codex exec`."""
    if not prompt or not str(prompt).strip():
        return {"ok": False, "error": "O campo 'prompt' nao pode ser vazio."}
    if sandbox not in ALLOWED_SANDBOXES:
        return {
            "ok": False,
            "error": "Sandbox invalido '{0}'. Use apenas: {1}.".format(
                sandbox, ", ".join(ALLOWED_SANDBOXES)
            ),
        }

    bin_path = resolver_codex_bin(codex_bin)
    target_cwd = resolver_cwd(cwd)
    tempo = DEFAULT_TIMEOUT if timeout is None else timeout

    fd, out_file = tempfile.mkstemp(prefix="codex_out_", suffix=".txt")
    os.close(fd)
    cmd = [
        bin_path,
        "exec",
        "-C",
        target_cwd,
        "-s",
        sandbox,
        "-c",
        'approval_policy="never"',
        "--color",
        "never",
        "--ephemeral",
        "-o",
        out_file,
    ]
    if sandbox == "workspace-write":
        cmd.append("--trust")
    if model and str(model).strip():
        cmd.extend(["-m", str(model).strip()])
    cmd.append("-")

    try:
        proc = subprocess.run(
            cmd,
            input=str(prompt),
            text=True,
            encoding="utf-8",
            errors="replace",
            capture_output=True,
            timeout=tempo,
        )
        response = ""
        if os.path.isfile(out_file):
            with open(out_file, "r", encoding="utf-8", errors="replace") as fh:
                response = fh.read().strip()
        if not response:
            response = (proc.stdout or "").strip()

        return {
            "ok": proc.returncode == 0,
            "returncode": proc.returncode,
            "response": response,
            "stderr": _truncar_texto(proc.stderr),
            "sandbox": sandbox,
            "cwd": target_cwd,
        }
    except subprocess.TimeoutExpired:
        return {
            "ok": False,
            "error": "Timeout ao executar codex exec apos {0}s.".format(tempo),
            "sandbox": sandbox,
            "cwd": target_cwd,
        }
    except Exception as exc:
        return {
            "ok": False,
            "error": str(exc),
            "sandbox": sandbox,
            "cwd": target_cwd,
        }
    finally:
        try:
            if os.path.isfile(out_file):
                os.remove(out_file)
        except OSError:
            pass


def executar_codex_review(
    cwd=None,
    base="",
    commit="",
    uncommitted=True,
    instructions="",
    timeout=None,
    codex_bin=None,
):
    """Executa uma revisao de codigo nao-interativa via `codex review`."""
    bin_path = resolver_codex_bin(codex_bin)
    target_cwd = resolver_cwd(cwd)
    tempo = DEFAULT_TIMEOUT if timeout is None else timeout

    cmd = [bin_path, "review"]
    if commit and str(commit).strip():
        cmd.extend(["--commit", str(commit).strip()])
    elif base and str(base).strip():
        cmd.extend(["--base", str(base).strip()])
    elif uncommitted:
        cmd.append("--uncommitted")

    stdin_data = None
    if instructions and str(instructions).strip():
        cmd.append("-")
        stdin_data = str(instructions)

    try:
        proc = subprocess.run(
            cmd,
            cwd=target_cwd,
            input=stdin_data,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=tempo,
        )
        return {
            "ok": proc.returncode == 0,
            "returncode": proc.returncode,
            "output": (proc.stdout or "").strip() or (proc.stderr or "").strip(),
            "cwd": target_cwd,
        }
    except subprocess.TimeoutExpired:
        return {
            "ok": False,
            "error": "Timeout ao executar codex review apos {0}s.".format(tempo),
            "cwd": target_cwd,
        }
    except Exception as exc:
        return {
            "ok": False,
            "error": str(exc),
            "cwd": target_cwd,
        }


def criar_servidor():
    """Instancia e configura o servidor MCPServer (mcp 2.x) para o Codex CLI."""
    from mcp.server.mcpserver import MCPServer

    mcp = MCPServer("codex")

    @mcp.tool()
    def codex_version():
        """Verifica se o Codex CLI esta acessivel e retorna a versao instalada."""
        return executar_codex_version()

    @mcp.tool()
    def codex_ask(prompt, cwd="", model="", sandbox="read-only"):
        """Delega uma tarefa ou pergunta nao-interativa ao Codex CLI."""
        return executar_codex_ask(
            prompt=prompt,
            cwd=cwd or None,
            model=model,
            sandbox=sandbox,
        )

    @mcp.tool()
    def codex_review(cwd="", base="", commit="", uncommitted=True, instructions=""):
        """Solicita uma revisao de codigo via `codex review` no repositorio informado."""
        return executar_codex_review(
            cwd=cwd or None,
            base=base,
            commit=commit,
            uncommitted=uncommitted,
            instructions=instructions,
        )

    return mcp


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Servidor MCP bridge para delegar tarefas ao Codex CLI."
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Valida importacao do MCP, exibe binario configurado e ferramentas registradas.",
    )
    args = parser.parse_args(argv)

    mcp = criar_servidor()

    if args.check:
        print("server: {0}".format(getattr(mcp, "name", "codex")))
        print("codex_bin: {0}".format(resolver_codex_bin()))
        print("tools: {0}".format(", ".join(REGISTERED_TOOLS)))
        return 0

    mcp.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
