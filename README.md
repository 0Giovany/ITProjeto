# ITProjeto — Cadastro de Usuários e Acessos

Sistema web para a equipe de TI controlar **quem tem acesso a quê**:
cadastro de usuários e sistemas, concessão e revogação de acessos com
nível de permissão e validade, alertas de acesso vencido e trilha de
auditoria de tudo que foi feito.

O problema que ele resolve: quando alguém muda de setor ou sai da empresa,
é comum o acesso continuar ativo porque ninguém lembra onde a pessoa tinha
permissão. Aqui isso fica visível — inclusive o alerta de **usuário inativo
ainda com acesso ativo**.

## Funcionalidades

- **Login de administrador** com senha guardada com hash
- **Usuários:** cadastro, edição, ativar/desativar, busca e filtros por
  status e setor
- **Sistemas:** cadastro com descrição e criticidade
  (baixa, média, alta, crítica)
- **Acessos:** concessão usuário ↔ sistema com nível
  (leitura, edição, administrador) e validade opcional; revogação com
  registro de data; bloqueio de acesso duplicado
- **Alertas visuais:** acesso vencido, vencendo em até 7 dias e usuário
  inativo ainda com acesso ativo
- **Dashboard:** usuários ativos, sistemas, acessos ativos, vencendo e
  acessos por sistema
- **Auditoria:** quem concedeu, revogou, ativou ou desativou, quando e o quê
- **Visual escuro com roxo**, responsivo para celular

## Como rodar

Requer Python 3.10+. Na primeira execução ele cria o banco SQLite e
popula dados fictícios de demonstração.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python3 app.py
```

Abra <http://127.0.0.1:5000> e entre com o usuário de demonstração:

- **E-mail:** `admin@itprojeto.local`
- **Senha:** `admin123`

> É um usuário fictício de demonstração, criado pelo seed. Num uso real,
> a senha e a chave secreta (`ITPROJETO_SECRET`) teriam que ser trocadas.

## Testes

```bash
python3 -m unittest discover -s tests -v
```

## Estrutura

```text
app.py            rotas, banco de dados, regras e seed de demonstração
templates/        telas (dashboard, usuários, sistemas, acessos, auditoria)
static/style.css  tema escuro com roxo
tests/            testes automatizados das regras principais
```

## Limitações (honestas)

- É um sistema de **controle e registro** de acessos: ele não cria nem
  remove a conta de verdade nos sistemas (não integra com Active
  Directory, Google Workspace etc.).
- Só existe o perfil administrador; não há login para o usuário comum
  consultar os próprios acessos.
- SQLite atende bem um time pequeno; para muitos administradores ao mesmo
  tempo, o caminho seria PostgreSQL/MySQL.
- Sem recuperação de senha e sem segundo fator no login.

## Próximos passos

- [ ] Solicitação de acesso com aprovação do gestor
- [ ] Exportar relatório de acessos em CSV
- [ ] Revisão periódica: listar acessos sem uso para recertificação

## Autor

**Giovany Guedes Moreno** — estudante de Ciência da Computação (Anhembi
Morumbi) e de Defesa Cibernética (FATEC Jundiaí).

Projeto de estudo desenvolvido com auxílio de IA, revisado e testado.

Licença MIT — veja [LICENSE](LICENSE).
