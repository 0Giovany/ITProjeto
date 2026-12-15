#!/usr/bin/env python3
"""
ITProjeto — cadastro de usuários e acessos.

Sistema web para a equipe de TI controlar quem tem acesso a quê:
usuários, sistemas, concessões com nível de permissão e validade,
alertas de acesso vencido e trilha de auditoria.

Python + Flask + SQLite. Rode com: python3 app.py
"""

import os
import sqlite3
from datetime import date, datetime, timedelta
from functools import wraps
from pathlib import Path

from flask import (
    Flask, flash, g, redirect, render_template, request, session, url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = Path(__file__).resolve().parent
NIVEIS = ("leitura", "edição", "administrador")
CRITICIDADES = ("baixa", "média", "alta", "crítica")


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("ITPROJETO_SECRET", "dev-troque-em-producao"),
        DATABASE=os.environ.get("ITPROJETO_DB", str(BASE_DIR / "itprojeto.db")),
    )
    if test_config:
        app.config.update(test_config)

    register_db(app)
    register_routes(app)
    with app.app_context():
        init_db()
    return app


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(current_app_db())
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def current_app_db():
    from flask import current_app
    return current_app.config["DATABASE"]


def register_db(app):
    @app.teardown_appcontext
    def close_db(_erro):
        db = g.pop("db", None)
        if db is not None:
            db.close()


def init_db():
    db = get_db()
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS administradores (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            senha_hash TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS usuarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            setor TEXT NOT NULL DEFAULT '',
            cargo TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'ativo'
                CHECK (status IN ('ativo', 'inativo')),
            criado_em TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS sistemas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL UNIQUE,
            descricao TEXT NOT NULL DEFAULT '',
            criticidade TEXT NOT NULL DEFAULT 'média'
        );
        CREATE TABLE IF NOT EXISTS acessos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            usuario_id INTEGER NOT NULL REFERENCES usuarios(id),
            sistema_id INTEGER NOT NULL REFERENCES sistemas(id),
            nivel TEXT NOT NULL DEFAULT 'leitura',
            status TEXT NOT NULL DEFAULT 'ativo'
                CHECK (status IN ('ativo', 'revogado')),
            concedido_em TEXT NOT NULL,
            validade TEXT,
            revogado_em TEXT
        );
        CREATE TABLE IF NOT EXISTS auditoria (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            admin_nome TEXT NOT NULL,
            acao TEXT NOT NULL,
            detalhe TEXT NOT NULL,
            criado_em TEXT NOT NULL
        );
        """
    )
    db.commit()
    if db.execute("SELECT COUNT(*) FROM administradores").fetchone()[0] == 0:
        seed(db)


def agora():
    return datetime.now().isoformat(sep=" ", timespec="seconds")


def seed(db):
    """Dados fictícios de demonstração, criados só na primeira execução."""
    db.execute(
        "INSERT INTO administradores (nome, email, senha_hash) VALUES (?, ?, ?)",
        ("Administrador", "admin@itprojeto.local",
         generate_password_hash("admin123")),
    )
    usuarios = [
        ("Marina Souza", "marina@empresa.local", "Comercial", "Analista", "ativo"),
        ("Carlos Lima", "carlos@empresa.local", "Financeiro", "Assistente", "ativo"),
        ("Ana Paula", "ana@empresa.local", "Vendas", "Consultora", "ativo"),
        ("Pedro Alves", "pedro@empresa.local", "Administrativo", "Auxiliar", "ativo"),
        ("Juliana Reis", "juliana@empresa.local", "RH", "Analista", "inativo"),
    ]
    db.executemany(
        "INSERT INTO usuarios (nome, email, setor, cargo, status, criado_em)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        [(*u, agora()) for u in usuarios],
    )
    sistemas = [
        ("ERP Financeiro", "Contas a pagar e receber", "crítica"),
        ("CRM de Vendas", "Funil e cadastro de clientes", "alta"),
        ("E-mail Corporativo", "Caixas de e-mail da empresa", "alta"),
        ("Portal do RH", "Holerites e férias", "média"),
    ]
    db.executemany(
        "INSERT INTO sistemas (nome, descricao, criticidade) VALUES (?, ?, ?)",
        sistemas,
    )
    hoje = date.today()
    acessos = [
        # usuario_id, sistema_id, nivel, validade (dias a partir de hoje)
        (1, 2, "edição", 90),
        (2, 1, "leitura", 5),      # vencendo
        (3, 2, "leitura", -3),     # vencido
        (4, 3, "leitura", None),   # sem validade
        (5, 4, "leitura", 60),     # usuária inativa ainda com acesso
        (1, 3, "leitura", None),
    ]
    for usuario_id, sistema_id, nivel, dias in acessos:
        validade = (hoje + timedelta(days=dias)).isoformat() if dias is not None else None
        db.execute(
            "INSERT INTO acessos (usuario_id, sistema_id, nivel, status,"
            " concedido_em, validade) VALUES (?, ?, ?, 'ativo', ?, ?)",
            (usuario_id, sistema_id, nivel, agora(), validade),
        )
    db.commit()


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("admin_id"):
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def registrar_auditoria(acao, detalhe):
    db = get_db()
    db.execute(
        "INSERT INTO auditoria (admin_nome, acao, detalhe, criado_em)"
        " VALUES (?, ?, ?, ?)",
        (session.get("admin_nome", "sistema"), acao, detalhe, agora()),
    )
    db.commit()


def register_routes(app):
    @app.route("/")
    def index():
        if session.get("admin_id"):
            return redirect(url_for("dashboard"))
        return redirect(url_for("login"))

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            email = request.form.get("email", "").strip().lower()
            senha = request.form.get("senha", "")
            admin = get_db().execute(
                "SELECT * FROM administradores WHERE email = ?", (email,)
            ).fetchone()
            if admin and check_password_hash(admin["senha_hash"], senha):
                session.clear()
                session["admin_id"] = admin["id"]
                session["admin_nome"] = admin["nome"]
                return redirect(url_for("dashboard"))
            flash("E-mail ou senha inválidos.", "erro")
        return render_template("login.html")

    @app.route("/logout")
    def logout():
        session.clear()
        return redirect(url_for("login"))

    # As próximas etapas registram dashboard, usuários, sistemas,
    # acessos e auditoria aqui dentro.
    register_dashboard(app)
    register_usuarios(app)
    register_sistemas(app)
    register_acessos(app)
    register_auditoria_page(app)


def register_dashboard(app):
    @app.route("/dashboard")
    @login_required
    def dashboard():
        db = get_db()
        hoje = date.today()
        em_7_dias = (hoje + timedelta(days=7)).isoformat()
        totais = {
            "usuarios_ativos": db.execute(
                "SELECT COUNT(*) FROM usuarios WHERE status='ativo'"
            ).fetchone()[0],
            "sistemas": db.execute(
                "SELECT COUNT(*) FROM sistemas").fetchone()[0],
            "acessos_ativos": db.execute(
                "SELECT COUNT(*) FROM acessos WHERE status='ativo'"
            ).fetchone()[0],
            "vencendo": db.execute(
                "SELECT COUNT(*) FROM acessos WHERE status='ativo'"
                " AND validade IS NOT NULL AND validade <= ?",
                (em_7_dias,)).fetchone()[0],
            "inativos_com_acesso": db.execute(
                "SELECT COUNT(DISTINCT u.id) FROM usuarios u"
                " JOIN acessos a ON a.usuario_id = u.id"
                " WHERE u.status='inativo' AND a.status='ativo'"
            ).fetchone()[0],
        }
        por_sistema = db.execute(
            "SELECT s.nome, COUNT(a.id) AS total FROM sistemas s"
            " LEFT JOIN acessos a ON a.sistema_id = s.id AND a.status='ativo'"
            " GROUP BY s.id ORDER BY total DESC, s.nome").fetchall()
        maior = max([r["total"] for r in por_sistema], default=0) or 1
        recentes = db.execute(
            "SELECT * FROM auditoria ORDER BY id DESC LIMIT 5").fetchall()
        return render_template(
            "dashboard.html", totais=totais, por_sistema=por_sistema,
            maior=maior, recentes=recentes)


def register_usuarios(app):
    @app.route("/usuarios")
    @login_required
    def usuarios():
        busca = request.args.get("q", "").strip()
        status = request.args.get("status", "").strip()
        setor = request.args.get("setor", "").strip()
        sql = (
            "SELECT u.*, COUNT(a.id) AS acessos_ativos FROM usuarios u"
            " LEFT JOIN acessos a ON a.usuario_id = u.id AND a.status = 'ativo'"
            " WHERE 1=1"
        )
        params = []
        if busca:
            sql += " AND (u.nome LIKE ? OR u.email LIKE ? OR u.cargo LIKE ?)"
            params += [f"%{busca}%"] * 3
        if status in ("ativo", "inativo"):
            sql += " AND u.status = ?"
            params.append(status)
        if setor:
            sql += " AND u.setor = ?"
            params.append(setor)
        sql += " GROUP BY u.id ORDER BY u.nome"
        db = get_db()
        setores = [r[0] for r in db.execute(
            "SELECT DISTINCT setor FROM usuarios WHERE setor != '' ORDER BY setor")]
        return render_template(
            "usuarios.html", usuarios=db.execute(sql, params).fetchall(),
            busca=busca, status=status, setor=setor, setores=setores)

    def salvar_usuario(usuario_id=None):
        nome = request.form.get("nome", "").strip()
        email = request.form.get("email", "").strip().lower()
        setor = request.form.get("setor", "").strip()
        cargo = request.form.get("cargo", "").strip()
        status = request.form.get("status", "ativo")
        if status not in ("ativo", "inativo"):
            status = "ativo"
        if not nome or not email:
            flash("Nome e e-mail são obrigatórios.", "erro")
            return None
        db = get_db()
        try:
            if usuario_id:
                db.execute(
                    "UPDATE usuarios SET nome=?, email=?, setor=?, cargo=?,"
                    " status=? WHERE id=?",
                    (nome, email, setor, cargo, status, usuario_id))
                acao = "editou usuário"
            else:
                db.execute(
                    "INSERT INTO usuarios (nome, email, setor, cargo, status,"
                    " criado_em) VALUES (?, ?, ?, ?, ?, ?)",
                    (nome, email, setor, cargo, status, agora()))
                acao = "cadastrou usuário"
            db.commit()
        except sqlite3.IntegrityError:
            flash("Já existe um usuário com esse e-mail.", "erro")
            return None
        registrar_auditoria(acao, f"{nome} <{email}>")
        flash("Usuário salvo.")
        return redirect(url_for("usuarios"))

    @app.route("/usuarios/novo", methods=["GET", "POST"])
    @login_required
    def usuario_novo():
        if request.method == "POST":
            resultado = salvar_usuario()
            if resultado:
                return resultado
        return render_template("usuario_form.html", usuario=None)

    @app.route("/usuarios/<int:usuario_id>/editar", methods=["GET", "POST"])
    @login_required
    def usuario_editar(usuario_id):
        usuario = get_db().execute(
            "SELECT * FROM usuarios WHERE id = ?", (usuario_id,)).fetchone()
        if usuario is None:
            flash("Usuário não encontrado.", "erro")
            return redirect(url_for("usuarios"))
        if request.method == "POST":
            resultado = salvar_usuario(usuario_id)
            if resultado:
                return resultado
        return render_template("usuario_form.html", usuario=usuario)

    @app.route("/usuarios/<int:usuario_id>/alternar-status", methods=["POST"])
    @login_required
    def usuario_alternar_status(usuario_id):
        db = get_db()
        usuario = db.execute(
            "SELECT * FROM usuarios WHERE id = ?", (usuario_id,)).fetchone()
        if usuario:
            novo = "inativo" if usuario["status"] == "ativo" else "ativo"
            db.execute("UPDATE usuarios SET status=? WHERE id=?",
                       (novo, usuario_id))
            db.commit()
            registrar_auditoria(
                "desativou usuário" if novo == "inativo" else "ativou usuário",
                f"{usuario['nome']} <{usuario['email']}>")
            flash(f"Usuário {usuario['nome']} agora está {novo}.")
        return redirect(url_for("usuarios"))


def register_sistemas(app):
    @app.route("/sistemas")
    @login_required
    def sistemas():
        linhas = get_db().execute(
            "SELECT s.*, COUNT(a.id) AS acessos_ativos FROM sistemas s"
            " LEFT JOIN acessos a ON a.sistema_id = s.id AND a.status = 'ativo'"
            " GROUP BY s.id ORDER BY s.nome").fetchall()
        return render_template("sistemas.html", sistemas=linhas)

    def salvar_sistema(sistema_id=None):
        nome = request.form.get("nome", "").strip()
        descricao = request.form.get("descricao", "").strip()
        criticidade = request.form.get("criticidade", "média")
        if criticidade not in CRITICIDADES:
            criticidade = "média"
        if not nome:
            flash("O nome do sistema é obrigatório.", "erro")
            return None
        db = get_db()
        try:
            if sistema_id:
                db.execute(
                    "UPDATE sistemas SET nome=?, descricao=?, criticidade=?"
                    " WHERE id=?", (nome, descricao, criticidade, sistema_id))
                acao = "editou sistema"
            else:
                db.execute(
                    "INSERT INTO sistemas (nome, descricao, criticidade)"
                    " VALUES (?, ?, ?)", (nome, descricao, criticidade))
                acao = "cadastrou sistema"
            db.commit()
        except sqlite3.IntegrityError:
            flash("Já existe um sistema com esse nome.", "erro")
            return None
        registrar_auditoria(acao, nome)
        flash("Sistema salvo.")
        return redirect(url_for("sistemas"))

    @app.route("/sistemas/novo", methods=["GET", "POST"])
    @login_required
    def sistema_novo():
        if request.method == "POST":
            resultado = salvar_sistema()
            if resultado:
                return resultado
        return render_template("sistema_form.html", sistema=None,
                               criticidades=CRITICIDADES)

    @app.route("/sistemas/<int:sistema_id>/editar", methods=["GET", "POST"])
    @login_required
    def sistema_editar(sistema_id):
        sistema = get_db().execute(
            "SELECT * FROM sistemas WHERE id = ?", (sistema_id,)).fetchone()
        if sistema is None:
            flash("Sistema não encontrado.", "erro")
            return redirect(url_for("sistemas"))
        if request.method == "POST":
            resultado = salvar_sistema(sistema_id)
            if resultado:
                return resultado
        return render_template("sistema_form.html", sistema=sistema,
                               criticidades=CRITICIDADES)


def situacao_acesso(acesso, hoje=None):
    """Classifica um acesso ativo: 'vencido', 'vencendo' (7 dias) ou 'ok'."""
    if acesso["status"] != "ativo" or not acesso["validade"]:
        return "ok"
    hoje = hoje or date.today()
    validade = date.fromisoformat(acesso["validade"])
    if validade < hoje:
        return "vencido"
    if validade <= hoje + timedelta(days=7):
        return "vencendo"
    return "ok"


def register_acessos(app):
    @app.route("/acessos")
    @login_required
    def acessos():
        status = request.args.get("status", "ativo").strip()
        sql = (
            "SELECT a.*, u.nome AS usuario_nome, u.status AS usuario_status,"
            " s.nome AS sistema_nome FROM acessos a"
            " JOIN usuarios u ON u.id = a.usuario_id"
            " JOIN sistemas s ON s.id = a.sistema_id WHERE 1=1")
        params = []
        if status in ("ativo", "revogado"):
            sql += " AND a.status = ?"
            params.append(status)
        sql += " ORDER BY a.validade IS NULL, a.validade, u.nome"
        linhas = []
        for linha in get_db().execute(sql, params).fetchall():
            item = dict(linha)
            item["situacao"] = situacao_acesso(linha)
            linhas.append(item)
        return render_template("acessos.html", acessos=linhas, status=status)

    @app.route("/acessos/novo", methods=["GET", "POST"])
    @login_required
    def acesso_novo():
        db = get_db()
        if request.method == "POST":
            usuario_id = request.form.get("usuario_id", type=int)
            sistema_id = request.form.get("sistema_id", type=int)
            nivel = request.form.get("nivel", "leitura")
            validade = request.form.get("validade", "").strip() or None
            if nivel not in NIVEIS:
                nivel = "leitura"
            usuario = db.execute("SELECT * FROM usuarios WHERE id = ?",
                                 (usuario_id,)).fetchone()
            sistema = db.execute("SELECT * FROM sistemas WHERE id = ?",
                                 (sistema_id,)).fetchone()
            if not usuario or not sistema:
                flash("Selecione um usuário e um sistema válidos.", "erro")
            elif validade:
                try:
                    date.fromisoformat(validade)
                except ValueError:
                    flash("Data de validade inválida.", "erro")
                    validade = "invalida"
            if usuario and sistema and validade != "invalida":
                duplicado = db.execute(
                    "SELECT id FROM acessos WHERE usuario_id=? AND sistema_id=?"
                    " AND status='ativo'", (usuario_id, sistema_id)).fetchone()
                if duplicado:
                    flash("Esse usuário já tem acesso ativo a esse sistema.",
                          "erro")
                else:
                    db.execute(
                        "INSERT INTO acessos (usuario_id, sistema_id, nivel,"
                        " status, concedido_em, validade)"
                        " VALUES (?, ?, ?, 'ativo', ?, ?)",
                        (usuario_id, sistema_id, nivel, agora(), validade))
                    db.commit()
                    registrar_auditoria(
                        "concedeu acesso",
                        f"{usuario['nome']} → {sistema['nome']} ({nivel})")
                    flash("Acesso concedido.")
                    return redirect(url_for("acessos"))
        usuarios = db.execute(
            "SELECT * FROM usuarios ORDER BY nome").fetchall()
        sistemas = db.execute(
            "SELECT * FROM sistemas ORDER BY nome").fetchall()
        return render_template("acesso_form.html", usuarios=usuarios,
                               sistemas=sistemas, niveis=NIVEIS)

    @app.route("/acessos/<int:acesso_id>/revogar", methods=["POST"])
    @login_required
    def acesso_revogar(acesso_id):
        db = get_db()
        acesso = db.execute(
            "SELECT a.*, u.nome AS usuario_nome, s.nome AS sistema_nome"
            " FROM acessos a JOIN usuarios u ON u.id = a.usuario_id"
            " JOIN sistemas s ON s.id = a.sistema_id WHERE a.id = ?",
            (acesso_id,)).fetchone()
        if acesso and acesso["status"] == "ativo":
            db.execute(
                "UPDATE acessos SET status='revogado', revogado_em=?"
                " WHERE id=?", (agora(), acesso_id))
            db.commit()
            registrar_auditoria(
                "revogou acesso",
                f"{acesso['usuario_nome']} → {acesso['sistema_nome']}")
            flash("Acesso revogado.")
        return redirect(url_for("acessos"))


def register_auditoria_page(app):
    @app.route("/auditoria")
    @login_required
    def auditoria():
        linhas = get_db().execute(
            "SELECT * FROM auditoria ORDER BY id DESC LIMIT 200").fetchall()
        return render_template("auditoria.html", registros=linhas)


app = create_app()

if __name__ == "__main__":
    app.run(debug=True)
