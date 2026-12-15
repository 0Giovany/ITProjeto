import sqlite3
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import create_app, situacao_acesso


class ITProjetoTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.tmp.close()
        self.app = create_app({"TESTING": True, "DATABASE": self.tmp.name,
                               "SECRET_KEY": "teste"})
        self.client = self.app.test_client()

    def tearDown(self):
        Path(self.tmp.name).unlink(missing_ok=True)

    def login(self):
        return self.client.post(
            "/login",
            data={"email": "admin@itprojeto.local", "senha": "admin123"})

    def db(self):
        conn = sqlite3.connect(self.tmp.name)
        conn.row_factory = sqlite3.Row
        return conn

    def test_paginas_exigem_login(self):
        for rota in ("/dashboard", "/usuarios", "/sistemas",
                     "/acessos", "/auditoria"):
            resposta = self.client.get(rota)
            self.assertEqual(resposta.status_code, 302, rota)
            self.assertIn("/login", resposta.headers["Location"])

    def test_login_certo_e_errado(self):
        errado = self.client.post(
            "/login",
            data={"email": "admin@itprojeto.local", "senha": "errada"})
        self.assertIn("inválidos", errado.get_data(as_text=True))
        certo = self.login()
        self.assertEqual(certo.status_code, 302)
        self.assertEqual(self.client.get("/dashboard").status_code, 200)

    def test_senha_guardada_com_hash(self):
        linha = self.db().execute(
            "SELECT senha_hash FROM administradores").fetchone()
        self.assertNotIn("admin123", linha["senha_hash"])

    def test_crud_usuario_e_auditoria(self):
        self.login()
        self.client.post("/usuarios/novo", data={
            "nome": "Teste Silva", "email": "teste@empresa.local",
            "setor": "TI", "cargo": "Analista", "status": "ativo"})
        usuario = self.db().execute(
            "SELECT * FROM usuarios WHERE email='teste@empresa.local'"
        ).fetchone()
        self.assertIsNotNone(usuario)

        self.client.post(f"/usuarios/{usuario['id']}/alternar-status")
        usuario = self.db().execute(
            "SELECT * FROM usuarios WHERE id=?", (usuario["id"],)).fetchone()
        self.assertEqual(usuario["status"], "inativo")

        acoes = [r["acao"] for r in self.db().execute(
            "SELECT acao FROM auditoria ORDER BY id")]
        self.assertIn("cadastrou usuário", acoes)
        self.assertIn("desativou usuário", acoes)

    def test_email_duplicado_e_recusado(self):
        self.login()
        resposta = self.client.post("/usuarios/novo", data={
            "nome": "Outra Marina", "email": "marina@empresa.local",
            "setor": "TI", "cargo": "", "status": "ativo"})
        self.assertIn("já existe", resposta.get_data(as_text=True).lower())

    def test_cadastro_sistema(self):
        self.login()
        self.client.post("/sistemas/novo", data={
            "nome": "VPN", "descricao": "Acesso remoto",
            "criticidade": "alta"})
        sistema = self.db().execute(
            "SELECT * FROM sistemas WHERE nome='VPN'").fetchone()
        self.assertEqual(sistema["criticidade"], "alta")

    def test_conceder_e_revogar_acesso_com_auditoria(self):
        self.login()
        # Marina (1) ainda não tem acesso ao ERP Financeiro (1).
        self.client.post("/acessos/novo", data={
            "usuario_id": "1", "sistema_id": "1", "nivel": "leitura",
            "validade": ""})
        acesso = self.db().execute(
            "SELECT * FROM acessos WHERE usuario_id=1 AND sistema_id=1"
        ).fetchone()
        self.assertEqual(acesso["status"], "ativo")

        # Duplicar acesso ativo é recusado.
        resposta = self.client.post("/acessos/novo", data={
            "usuario_id": "1", "sistema_id": "1", "nivel": "edição",
            "validade": ""})
        self.assertIn("já tem acesso ativo",
                      resposta.get_data(as_text=True))

        self.client.post(f"/acessos/{acesso['id']}/revogar")
        acesso = self.db().execute(
            "SELECT * FROM acessos WHERE id=?", (acesso["id"],)).fetchone()
        self.assertEqual(acesso["status"], "revogado")
        self.assertIsNotNone(acesso["revogado_em"])

        acoes = [r["acao"] for r in self.db().execute(
            "SELECT acao FROM auditoria ORDER BY id")]
        self.assertIn("concedeu acesso", acoes)
        self.assertIn("revogou acesso", acoes)

    def test_situacao_validade(self):
        hoje = date.today()
        base = {"status": "ativo"}
        self.assertEqual(situacao_acesso(
            {**base, "validade": (hoje - timedelta(days=1)).isoformat()}),
            "vencido")
        self.assertEqual(situacao_acesso(
            {**base, "validade": (hoje + timedelta(days=3)).isoformat()}),
            "vencendo")
        self.assertEqual(situacao_acesso(
            {**base, "validade": (hoje + timedelta(days=90)).isoformat()}),
            "ok")
        self.assertEqual(situacao_acesso({**base, "validade": None}), "ok")
        self.assertEqual(situacao_acesso(
            {"status": "revogado",
             "validade": (hoje - timedelta(days=1)).isoformat()}), "ok")

    def test_dashboard_mostra_alertas_do_seed(self):
        self.login()
        html = self.client.get("/dashboard").get_data(as_text=True)
        self.assertIn("Usuários ativos", html)
        self.assertIn("Acessos ativos por sistema", html)
        acessos = self.client.get("/acessos").get_data(as_text=True)
        self.assertIn("vencido", acessos)
        self.assertIn("usuário inativo com acesso", acessos)


if __name__ == "__main__":
    unittest.main()
