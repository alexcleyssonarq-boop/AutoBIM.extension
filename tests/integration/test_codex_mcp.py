# -*- coding: utf-8 -*-
"""Testes unitarios do bridge MCP para o Codex CLI."""

import os
import sys
import unittest
from unittest import mock

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPTS_DIR = os.path.join(ROOT_DIR, "scripts")
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)

import codex_mcp_server  # noqa: E402


class _FakeCompleted(object):
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


class TestCodexMcpServer(unittest.TestCase):
    def test_registered_tools(self):
        self.assertEqual(
            codex_mcp_server.REGISTERED_TOOLS,
            ("codex_version", "codex_ask", "codex_review"),
        )

    def test_executar_codex_version(self):
        with mock.patch("subprocess.run", return_value=_FakeCompleted(0, stdout="codex-cli 0.180.0\n")) as m_run:
            res = codex_mcp_server.executar_codex_version(codex_bin="codex.cmd")
            self.assertTrue(res["ok"])
            self.assertEqual(res["version"], "codex-cli 0.180.0")
            self.assertEqual(m_run.call_args[0][0], ["codex.cmd", "--version"])

    def test_executar_codex_ask_bloqueia_sandbox_invalido(self):
        res = codex_mcp_server.executar_codex_ask(
            prompt="Revisar arquivo",
            sandbox="danger-full-access",
            codex_bin="codex.cmd",
        )
        self.assertFalse(res["ok"])
        self.assertIn("Sandbox invalido", res["error"])

        vazio = codex_mcp_server.executar_codex_ask(prompt="   ", codex_bin="codex.cmd")
        self.assertFalse(vazio["ok"])

    def test_executar_codex_ask_monta_comando_e_le_arquivo_saida(self):
        def _fake_run(cmd, **kwargs):
            idx = cmd.index("-o")
            out_path = cmd[idx + 1]
            with open(out_path, "w", encoding="utf-8") as fh:
                fh.write("Resposta final do Codex")
            return _FakeCompleted(0, stdout="log intermediario", stderr="")

        with mock.patch("subprocess.run", side_effect=_fake_run) as m_run:
            res = codex_mcp_server.executar_codex_ask(
                prompt="Explique o modulo",
                cwd=r"G:\Downloads\AutoBIM.extension",
                model="gpt-5-codex",
                sandbox="workspace-write",
                codex_bin="codex.cmd",
            )
            self.assertTrue(res["ok"])
            self.assertEqual(res["response"], "Resposta final do Codex")
            cmd = m_run.call_args[0][0]
            self.assertEqual(cmd[:3], ["codex.cmd", "exec", "-C"])
            self.assertIn("workspace-write", cmd)
            self.assertIn("-c", cmd)
            self.assertIn('approval_policy="never"', cmd)
            self.assertIn("--trust", cmd)
            self.assertIn("--ephemeral", cmd)
            self.assertIn("-m", cmd)
            self.assertIn("gpt-5-codex", cmd)
            self.assertEqual(cmd[-1], "-")
            self.assertEqual(m_run.call_args[1]["input"], "Explique o modulo")

    def test_executar_codex_review_modos(self):
        with mock.patch("subprocess.run", return_value=_FakeCompleted(0, stdout="ok diff")) as m_run:
            r1 = codex_mcp_server.executar_codex_review(uncommitted=True, codex_bin="codex.cmd")
            self.assertTrue(r1["ok"])
            self.assertEqual(r1["output"], "ok diff")
            self.assertEqual(m_run.call_args[0][0], ["codex.cmd", "review", "--uncommitted"])

            codex_mcp_server.executar_codex_review(base="main", codex_bin="codex.cmd")
            self.assertEqual(m_run.call_args[0][0], ["codex.cmd", "review", "--base", "main"])

            codex_mcp_server.executar_codex_review(
                commit="abc123",
                instructions="Foco em IronPython 2.7",
                codex_bin="codex.cmd",
            )
            self.assertEqual(m_run.call_args[0][0], ["codex.cmd", "review", "--commit", "abc123", "-"])
            self.assertEqual(m_run.call_args[1]["input"], "Foco em IronPython 2.7")


if __name__ == "__main__":
    unittest.main()
