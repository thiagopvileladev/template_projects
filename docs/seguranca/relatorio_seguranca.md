# Relatório de Segurança — TrackVault

Síntese das análises de segurança exigidas na seção 7.5 da especificação: **SAST** (análise estática do código e das dependências, sem executar a aplicação) e **DAST** (análise dinâmica da aplicação em execução).

| Análise | Situação | Evidências |
|---|---|---|
| SAST | ✅ Concluída | [`sast/1-inicial/`](sast/1-inicial/), [`sast/2-final/`](sast/2-final/) |
| DAST | ✅ Concluída | [`dast/zap-plano.yaml`](dast/zap-plano.yaml), [`dast/1-inicial/`](dast/1-inicial/), [`dast/2-final/`](dast/2-final/) |

---

## 1. SAST — Análise estática

### 1.1 Antes: escopo e alvo

| Item | Valor |
|---|---|
| Alvo | Código-fonte do repositório TrackVault (Python/Django) e dependências de produção (`requirements.txt`) |
| Pertence ao grupo | Sim, repositório do próprio grupo |
| Commit-base analisado | `d475b42` (branch `main`, 17/11/2026), etapa 11 concluída |
| Incluído | Todos os arquivos `.py` do projeto (apps `accounts`, `acervo`, `api`, `core`, `config`), inclusive testes |
| Excluído | `.venv/` (bibliotecas de terceiros), `staticfiles/` (gerado), `static/vendor/` (Bootstrap minificado), `docs/` |
| Ambiente | Windows 11, Python 3.14.0, ambiente virtual do projeto |

### 1.2 Durante: ferramentas e execução

Data da execução: **17/11/2026**.

| Ferramenta | Versão | Tipo | Comando | Duração |
|---|---|---|---|---|
| [Bandit](https://bandit.readthedocs.io/) | 1.9.4 | SAST de código Python | `bandit -r . -x ./.venv,./staticfiles,./htmlcov -f json` | ~1,3 s |
| [Semgrep](https://semgrep.dev/) | 1.186.0 | SAST de código com regras de Python, Django e segredos | `semgrep scan --config p/python --config p/django --config p/secrets --metrics=off --exclude=.venv --exclude=staticfiles --exclude=htmlcov --exclude=static/vendor --exclude=docs` | ~6 s |
| [pip-audit](https://pypi.org/project/pip-audit/) | 2.10.1 | Análise de dependências (CVEs conhecidas, base PyPI/OSV) | `pip-audit -r requirements.txt -f json` | ~28 s |

O pip-audit complementa o SAST, sem substituí-lo, como orienta a especificação. Além das ferramentas, foi feita **revisão manual de código** focada em autenticação, controle de acesso e limites de uso, que ferramentas de padrão não detectam.

Relatórios brutos guardados em [`sast/1-inicial/`](sast/1-inicial/) (`bandit.json`, `bandit.txt`, `semgrep.json`, `pip-audit.json`).

### 1.3 Resultado da análise inicial

| Fonte | Achados | Alta | Média | Baixa |
|---|---|---|---|---|
| Bandit | 16 | 0 | 0 | 16 |
| Semgrep | 2 | 1 (ERROR) | 1 (WARNING) | 0 |
| pip-audit (25 pacotes) | 0 | — | — | — |
| Revisão manual de código | 2 | 0 | 2 | 0 |
| Revisão de configuração da infraestrutura (Supabase) | 1 | 1 | 0 | 0 |
| **Total** | **21** | **2** | **3** | **16** |

### 1.4 Depois: triagem, priorização e correções

Classificação: **severidade** (impacto se explorado) × **probabilidade** (facilidade de explorar no TrackVault) → **prioridade**.

#### Achados confirmados e corrigidos

| ID | Fonte | Achado | Severidade | Probabilidade | Prioridade | Correção |
|---|---|---|---|---|---|---|
| SAST-04 | Revisão de configuração (17/11/2026, ao criar o banco) | **Tabelas do Django expostas pela Data API do Supabase.** O Supabase publica automaticamente o schema `public` por uma API REST acessível com a chave `anon` (considerada pública). As 16 tabelas criadas pelas migrations estavam sem Row Level Security e com `SELECT` liberado para `anon` e `authenticated`, incluindo `accounts_usuario` (e-mails e hashes de senha), contornando todo o controle de acesso do Django. | **Alta** (dados pessoais e hashes de senha) | Média (exige a chave anon do projeto, que não é tratada como segredo pelo Supabase) | **1** | Migration versionada `core/migrations/0001_protege_tabelas_supabase.py`: ativa RLS em todas as tabelas, revoga os privilégios de `anon`/`authenticated` e altera os privilégios padrão para que tabelas futuras também nasçam protegidas. O Django conecta como `postgres` (dono das tabelas, com `BYPASSRLS`) e não é afetado. Em SQLite a migration não faz nada. |
| SAST-01 | Revisão manual | **Login do site sem limite de tentativas.** A tela `/contas/entrar/` aceitava tentativas ilimitadas de senha (força bruta / *credential stuffing*). A API já tinha limite, o site não. | Média | Alta (ataque automatizável) | **1** | Bloqueio por conta: após 5 senhas erradas para um e-mail, novas tentativas são recusadas por 15 min, mesmo com a senha certa. O contador é compartilhado entre o site e a API (`accounts/protecao.py`). Em produção o cache fica no banco, compartilhado entre os workers do gunicorn. |
| SAST-02 | Revisão manual + verificação em produção | **Limite da API ineficaz (identificação errada do cliente).** (a) Sem `NUM_PROXIES`, o DRF usa o `X-Forwarded-For` inteiro como identidade do cliente; trocando o valor a cada requisição, o atacante escapava do limite de 5 tentativas/min em `/auth/token/`. (b) A primeira correção (`NUM_PROXIES=1`) passou nos testes locais, mas **falhou em produção**: no Render, a requisição atravessa Cloudflare e proxies internos rotativos (`10.x.x.x`), e o limite passou a contar por proxy. Em produção, 7 tentativas seguidas não foram bloqueadas; a tabela de cache mostrou 3 "clientes" diferentes para um único cliente real. | Média | Alta | **2** | `NUM_PROXIES=0` (o `X-Forwarded-For` é ignorado) e o middleware `core/middleware.py` usa o cabeçalho `CF-Connecting-IP`, preenchido pelo Cloudflare, como IP do cliente (`CLIENT_IP_HEADER`, ativo só no Render). |
| SAST-03 | Semgrep `csv-writer-injection` | **CSV injection na exportação do relatório.** Já havia proteção para os campos de texto, mas ela não cobria todas as colunas nem fórmulas precedidas de espaço (`"  =1+1"`). | Baixa (exige o usuário abrir o CSV no Excel e aceitar avisos) | Baixa | **3** | Sanitização aplicada a **todas** as células, inclusive após espaços, e ampliada para `\|` e `%` (`_linha_csv_segura`, `acervo/views.py`). |

Cada correção tem teste automatizado:

| ID | Teste | Evidência |
|---|---|---|
| SAST-04 | Verificação direta no banco do Supabase antes e depois da migration | **Antes:** 16 tabelas, 0 com RLS, 16 com `SELECT` para `anon`. **Depois:** 16 com RLS, 0 privilégios para `anon`/`authenticated`; `SET ROLE anon; SELECT ... FROM accounts_usuario` → `InsufficientPrivilege`; o Django continua lendo e gravando normalmente. |
| SAST-01 | `accounts/tests.py::test_bloqueia_apos_5_tentativas_erradas`, `test_login_certo_zera_contagem`; `api/tests.py::test_bloqueio_por_conta_compartilhado_com_o_site` | 6ª tentativa com a senha certa é recusada |
| SAST-02 | `api/tests.py::test_x_forwarded_for_forjado_nao_burla_limite`, `test_render_proxies_rotativos_usam_ip_do_cloudflare`, `test_cabecalho_de_ip_invalido_e_ignorado` | **Sem a correção** os testes falham (`[400, 400, 400, 400, 400, 400]`, idêntico ao observado em produção); **com a correção** a 6ª tentativa retorna `429`. **Verificação em produção (17/11/2026):** uso normal → `[400×5, 429, 429]`; forjando `X-Forwarded-For` → `[400×5, 429, 429]`; forjando `CF-Connecting-IP` → `403` do próprio Cloudflare em todas as tentativas. |
| SAST-03 | `acervo/tests_relatorio.py::test_csv_neutraliza_formulas`, `test_csv_neutraliza_formula_apos_espacos` | Células perigosas exportadas como texto (`'=...`) |

#### Falsos positivos

| Fonte | Regra | Local | Por que é falso positivo | Tratamento |
|---|---|---|---|---|
| Bandit | B105 *hardcoded password* | `acervo/services/spotify_service.py:24` | `TOKEN_URL` é a URL pública do OAuth do Spotify; o nome da variável contém "token" | `# nosec B105` (justificativa registrada nesta tabela) |
| Bandit | B105 | `acervo/services/spotify_service.py:26` | `CACHE_TOKEN` é o nome da chave no cache | `# nosec B105` (justificativa registrada nesta tabela) |
| Bandit | B105 | `api/views.py:149` | Texto de exemplo na documentação Swagger (`"sua-senha"`) | `# nosec B105` (justificativa registrada nesta tabela) |
| Bandit | B105 | `config/settings.py:167` | `'5/min'` é a taxa de requisições do limite `token` | `# nosec B105` (justificativa registrada nesta tabela) |
| Bandit | B105/B106 | 12 ocorrências em `*/tests.py` e `acervo/tests_*.py` | Senhas e tokens **fictícios** criados no banco temporário dos testes, destruído ao final; não dão acesso a nenhum ambiente real | Mantidos e documentados (ver riscos aceitos) |
| Semgrep | `logger-credential-disclosure` | `acervo/services/spotify_service.py:111` | A mensagem contém a palavra "token", mas registra apenas o **tipo** da exceção (ex.: `Timeout`), nunca o token ou as credenciais | `# nosemgrep` (justificativa registrada nesta tabela) |
| Semgrep | `csv-writer-injection` (após a correção) | `acervo/views.py` | A regra não reconhece o sanitizador próprio `_linha_csv_segura`, coberto por testes | `# nosemgrep` (justificativa registrada nesta tabela) |

#### Riscos aceitos

| Risco | Justificativa |
|---|---|
| Senhas fictícias em arquivos de teste (alertas B105/B106 do Bandit) | Necessárias para testar autenticação; existem só no banco temporário dos testes. Credenciais reais (`SECRET_KEY`, banco, Spotify, admin, contas de demonstração) vêm exclusivamente de variáveis de ambiente. |
| `SECURE_HSTS_PRELOAD` desativado (aviso do `manage.py check --deploy`) | A lista de *preload* dos navegadores exige domínio próprio; não se aplica ao subdomínio `*.onrender.com`. O HSTS está ativo (30 dias, `includeSubDomains`). |
| Bloqueio por conta pode ser usado para travar o login de um usuário por 15 min (negação de serviço direcionada) | Trade-off consciente: impedir a força bruta é mais importante no contexto acadêmico; o bloqueio expira sozinho e não afeta outras contas. |
| Identificação do cliente depende do Cloudflare na frente do Render (`CF-Connecting-IP`) | Verificado em produção: o Cloudflare recusa requisições que tentam enviar esse cabeçalho. Se o Render deixar de usar o Cloudflare, o cabeçalho deixa de chegar e o middleware mantém o `REMOTE_ADDR` (o limite fica menos eficaz, mas nada quebra); o teste em produção deve ser repetido após mudanças de infraestrutura. |
| `SECURE_HSTS_PRELOAD` e `SECRET_KEY` | O aviso `security.W009` do primeiro deploy (chave gerada pelo Render com menos de 50 caracteres) foi corrigido trocando a `SECRET_KEY` por uma de 50 caracteres gerada com `get_random_secret_key()`. |

### 1.5 Verificação: nova análise após as correções

Relatórios em [`sast/2-final/`](sast/2-final/).

| Fonte | Inicial | Final | Observação |
|---|---|---|---|
| Semgrep | 2 | **0** | 1 corrigido (SAST-03) + 1 falso positivo anotado |
| Bandit — código da aplicação | 4 | **0** | Falsos positivos anotados com `# nosec B105`; justificativas registradas na tabela de falsos positivos |
| Bandit — arquivos de teste | 12 | 18 | Apenas senhas fictícias de teste (risco aceito); o número subiu porque foram criados testes novos para SAST-01 e SAST-02 |
| pip-audit | 0 | **0** | 25 pacotes, nenhuma CVE conhecida |
| Revisão manual | 2 | **0** | SAST-01 e SAST-02 corrigidos e cobertos por testes |
| Revisão de configuração (Supabase) | 1 | **0** | SAST-04 corrigido por migration e verificado no banco |
| Testes automatizados | 95 aprovados | **102 aprovados** | 7 testes novos de segurança |

### 1.6 Como reproduzir

```bash
pip install -r requirements-dev.txt
bandit -r . -x ./.venv,./staticfiles,./htmlcov
semgrep scan --config p/python --config p/django --config p/secrets --metrics=off \
  --exclude=.venv --exclude=staticfiles --exclude=htmlcov --exclude=static/vendor --exclude=docs
pip-audit -r requirements.txt
```

---

## 2. DAST — Análise dinâmica

### 2.1 Antes: escopo e alvo

| Item | Valor |
|---|---|
| Alvo | `https://trackvault-3hpa.onrender.com`, aplicação do próprio grupo, hospedada na conta do grupo no Render (regra ética da seção 7.5) |
| Fora do escopo | Spotify, Supabase, Cloudflare, Render e qualquer domínio de terceiros: os contextos do ZAP só incluem o domínio do TrackVault |
| Commit implantado | `f4e568d` (branch `main`) |
| Dados | Banco de produção apenas com os dados fictícios de demonstração (`popular_demo`); nenhum dado pessoal real |
| Rotas excluídas da varredura **ativa** | `/contas/cadastro/` (o ataque criaria centenas de contas falsas no banco de produção) e `/contas/sair/` (encerraria a sessão). Essas rotas passam pelo spider e pela varredura passiva. |
| Autenticação | Varredura sem login. As áreas logadas são cobertas pela varredura passiva das páginas públicas, pelos testes automatizados de controle de acesso e pelos testes de regressão (seção 2.4). |

### 2.2 Durante: ferramenta e execução

| Item | Valor |
|---|---|
| Ferramenta | **OWASP ZAP 2.17.0**, Automation Framework, modo linha de comando (`-cmd`) |
| Configuração (versionada) | [`dast/zap-plano.yaml`](dast/zap-plano.yaml): importação OpenAPI (`/api/v1/schema/`) → spider (profundidade 6) → varredura passiva → varredura ativa (2 threads, 150 ms entre requisições, máx. 3 min por regra e 40 min no total) → relatórios HTML/JSON/MD |
| Execução | [`dast/rodar_zap.ps1`](dast/rodar_zap.ps1), que registra data, duração, commit e responsável em `execucao.txt` |
| Data e duração | 18/11/2026, 08:28 → 09:08 (**40,5 min**); executado por Marcio Tavares |
| Cobertura | 14 URLs importadas da API + 88 URLs descobertas pelo spider |
| Relatórios brutos | [`dast/1-inicial/`](dast/1-inicial/) (`zap-relatorio.html`, `.json`, `.md`, log da execução) |

### 2.3 Resultado da varredura inicial

| Risco (ZAP) | Tipos de alerta |
|---|---|
| Alto | 1 |
| Médio | 3 |
| Baixo | 2 |
| Informativo | 6 |
| **Total** | **12** |

### 2.4 Depois: triagem, falsos positivos e correções

| ID | Alerta do ZAP (plugin) | Risco ZAP | Veredito | Prioridade | Tratamento |
|---|---|---|---|---|---|
| DAST-01 | SQL Injection – SQLite (Time Based) (40024) em `/faixas/?artista=` e `PUT /api/v1/avaliacoes/{id}/` | Alto | **Falso positivo** | — | Ver análise abaixo. Teste de regressão `core/tests_seguranca.py::InjecaoSqlTests`. |
| DAST-02 | Content Security Policy Header Not Set (10038) | Médio | **Confirmado** | **1** | `CabecalhosSegurancaMiddleware` (`core/middleware.py`) envia CSP restritiva: `default-src 'self'; script-src 'self'; style-src 'self'; frame-ancestors 'none'; object-src 'none'...`. Todo JS/CSS inline foi removido dos templates (confirmação de exclusão em `static/js/trackvault.js`, barras do relatório com classes CSS). Só a página do Swagger aceita CSS inline (exigência do Swagger UI); scripts continuam restritos. Também foi adicionado `Permissions-Policy`. |
| DAST-04 | Sub Resource Integrity Attribute Missing (90003) | Médio | **Confirmado** | **2** | O Google Fonts gera o CSS dinamicamente, o que impede usar SRI. As fontes Inter e Montserrat (SIL OFL 1.1) passaram a ser hospedadas no próprio site (`static/fonts/`), eliminando a dependência externa e o envio do IP dos visitantes ao Google. |
| DAST-06 | Cross-Domain JavaScript Source File Inclusion (10017) | Baixo | **Confirmado** | **3** | O Swagger UI era carregado de `cdn.jsdelivr.net/npm/swagger-ui-dist@latest`: uma versão que muda sozinha e que um comprometimento do CDN poderia alterar (cadeia de suprimentos). Passou a ser servido localmente (`drf-spectacular-sidecar`, versão fixa) pela `SpectacularSwaggerSplitView`, sem script inline. O Redoc, que carregava Google Fonts e script inline, foi removido; o Swagger e o esquema OpenAPI continuam documentando toda a API. |
| DAST-05 | Cookie No HttpOnly Flag (10010), cookie `csrftoken` | Baixo | **Confirmado** | **4** | `CSRF_COOKIE_HTTPONLY = True`. O TrackVault não lê o cookie CSRF por JavaScript (formulários usam o campo oculto; a API usa token Bearer). O cookie de sessão já era HttpOnly. |
| DAST-03 | Cross-Domain Misconfiguration (10098), `Access-Control-Allow-Origin: *` nos estáticos | Médio | Confirmado, impacto baixo | **5** | O WhiteNoise adiciona o cabeçalho por padrão. Os arquivos são públicos e sem credenciais, mas o site não precisa servi-los a outras origens: o cabeçalho é removido (`WHITENOISE_ADD_HEADERS_FUNCTION`). |
| — | Information Disclosure – Suspicious Comments (10027) | Info | Falso positivo | — | Comentário de licença dentro do `bootstrap.bundle.min.js` (biblioteca de terceiros); não expõe informação do TrackVault. |
| — | User Controllable HTML Element Attribute (10031) | Info | Falso positivo | — | Os filtros da busca são devolvidos nos campos do formulário (comportamento esperado). O Django escapa todo valor exibido (autoescape), e a varredura ativa de XSS não encontrou injeção. |
| — | Re-examine Cache-control Directives (10015) | Info | Aceito | — | Páginas públicas e respostas da API pública sem dados pessoais. |
| — | Authentication Request Identified (10111), Session Management Response Identified (10112), Modern Web Application (10109) | Info | Informativo | — | Apenas identificam formulários de login e o uso de JavaScript; não são vulnerabilidades. |

#### Análise do DAST-01 (falso positivo)

O ZAP mede se o tempo de resposta cresce quando envia uma expressão "pesada" de SQLite (`randomblob`). A própria evidência do alerta não sustenta a hipótese: requisição original **450 ms**, ataque menor **430 ms** (mais rápido), ataque 10× maior **668 ms**. A diferença é compatível com a variação de rede de uma instância gratuita sob carga.

Reprodução controlada em produção (18/11/2026, 8 requisições de cada tipo em `/faixas/?artista=`):

| Valor enviado | Mediana | Mín. | Máx. |
|---|---|---|---|
| `ZAP` (normal) | 955 ms | 741 ms | 1169 ms |
| `case randomblob(100000000) ...` | 879 ms | 785 ms | 1837 ms |
| `case randomblob(1000000000) ...` (10× maior) | 827 ms | 746 ms | 1164 ms |
| `ZAP' \|\| pg_sleep(5) \|\| '` (PostgreSQL) | — | — | bloqueado (HTTP 403) antes de chegar à aplicação |

Não há correlação entre o tamanho do ataque e o tempo de resposta. Além disso: (1) o banco é PostgreSQL, que não tem `randomblob`; (2) toda consulta passa pelo ORM do Django, que envia os valores como parâmetros separados do SQL; (3) `PUT /api/v1/avaliacoes/{id}/` exige token e respondeu 401 sem consultar o banco.

#### Riscos aceitos

| Risco | Justificativa |
|---|---|
| `style-src 'unsafe-inline'` apenas em `/api/v1/docs/` | O template do drf-spectacular e o Swagger UI usam CSS inline. CSS inline não executa código; `script-src` continua `'self'` nessa página. |
| `img-src` aceita qualquer origem HTTPS | As capas vêm do CDN do Spotify e o curador pode informar a URL de uma capa manualmente. Imagens não executam código. |
| Cadastro e logout fora da varredura ativa | Evita poluir o banco de produção com contas falsas. O cadastro tem validação no servidor, proteção CSRF e testes automatizados (`accounts/tests.py`). |

### 2.5 Verificação: nova varredura após as correções

Mesmo plano (`zap-plano.yaml`), mesma ferramenta e mesmo alvo. Relatórios brutos em [`dast/2-final/`](dast/2-final/).

| Item | Varredura inicial | Varredura final |
|---|---|---|
| Data / duração | 18/11/2026 08:28, 40,5 min | 18/11/2026 09:30, 40,6 min |
| Commit implantado | `f4e568d` | `100bb0f` (correções DAST) |
| Executado por | Marcio Tavares | Marcio Tavares |
| URLs da API (OpenAPI) / spider | 14 / 88 | 14 / **137** |

A varredura final explorou mais páginas: com o Swagger servido pelo próprio site, o spider passou a seguir os links da documentação e testou combinações de parâmetros da API (paginação) que não apareceram na primeira rodada.

#### Comparação por alerta

| Alerta do ZAP | Inicial | Final | Situação |
|---|---|---|---|
| SQL Injection – SQLite (Time Based) | Alto ×2 | — | Falso positivo (DAST-01); não reapareceu |
| Content Security Policy Header Not Set | Médio ×5 | — | **Corrigido** (DAST-02) |
| Sub Resource Integrity Attribute Missing | Médio ×5 | — | **Corrigido** (DAST-04) |
| Cross-Domain Misconfiguration | Médio ×4 | — | **Corrigido** (DAST-03) |
| Cross-Domain JavaScript Source File Inclusion | Baixo ×2 | — | **Corrigido** (DAST-06) |
| Cookie No HttpOnly Flag | Baixo ×5 | — | **Corrigido** (DAST-05) |
| SQL Injection (genérico) | — | Alto ×7 | Novo; **falso positivo** (DAST-07, abaixo) |
| CSP: style-src unsafe-inline | — | Médio ×1 | Novo; **risco aceito** (DAST-08, abaixo) |
| Timestamp Disclosure – Unix | — | Baixo ×5 | Novo; **falso positivo** (DAST-09, abaixo) |
| Information Disclosure – Suspicious Comments | Info ×1 | Info ×3 | Falso positivo: comentários de licença no Bootstrap e no Swagger UI |
| Demais informativos (10031, 10111, 10112, 10109, 10015) | Info | Info | Inalterados; ver seção 2.4 |

| Risco (ZAP) | Inicial | Final |
|---|---|---|
| Alto | 1 | 1 (falso positivo) |
| Médio | 3 | 1 (risco aceito) |
| Baixo | 2 | 1 (falso positivo) |
| Informativo | 6 | 6 |

**Resultado:** os 5 achados confirmados na varredura inicial foram corrigidos e não reapareceram. Os 3 alertas novos foram analisados: 2 são falsos positivos comprovados e 1 é o risco aceito já documentado.

#### Triagem dos alertas novos

| ID | Alerta (plugin) | Veredito | Análise |
|---|---|---|---|
| DAST-07 | SQL Injection (40018) nos parâmetros `page` e `page_size` de `/api/v1/avaliacoes/` e `/api/v1/colecoes/` | **Falso positivo** | O ZAP considerou que `page=12-2` "reproduziu" o resultado de `page=10`. Reprodução em produção: qualquer página inexistente (`10`, `999`, `abc`, `12-2`, `10' AND '1'='1' --`) devolve a **mesma** resposta `404 {"detail": "Página inválida."}`. Em `page_size`, prova direta: `page_size=5` → 5 itens; `page_size=7-2` → **12 itens** (o padrão), e não 5, porque o DRF converte o valor para inteiro e ignora o que não é número. Os parâmetros nunca chegam ao SQL como texto. Teste de regressão: `core/tests_seguranca.py::InjecaoSqlTests::test_paginacao_da_api_nao_avalia_expressoes`. |
| DAST-08 | CSP: style-src unsafe-inline (10055) em `/api/v1/docs/` | **Risco aceito** | Exceção deliberada, descrita em "Riscos aceitos" (seção 2.4): só a página do Swagger aceita CSS inline, que o Swagger UI exige; `script-src` continua `'self'`. As demais páginas usam `style-src 'self'`. |
| DAST-09 | Timestamp Disclosure – Unix (10096) em `swagger-ui-standalone-preset.js` | **Falso positivo** | Os "timestamps" são constantes de algoritmos de hash dentro da biblioteca minificada (ex.: `1732584193` = `0x67452301`, valor inicial do MD5/SHA-1; `1518500249` = `0x5A827999`, constante do SHA-1). Não são datas nem informação do TrackVault. |

#### Conclusão do DAST

| Situação | Quantidade |
|---|---|
| Achados confirmados e corrigidos | 5 (DAST-02 a DAST-06) |
| Falsos positivos comprovados | 3 (DAST-01, DAST-07, DAST-09) + comentários de bibliotecas |
| Riscos aceitos | 1 (DAST-08), mais os listados na seção 2.4 |
| Achados confirmados em aberto | **0** |

A Cloudflare na frente do Render bloqueou parte dos ataques (ex.: `pg_sleep`, HTTP 403), mas nenhum achado foi descartado por esse motivo: os falsos positivos foram comprovados contra a própria aplicação e cobertos por testes automatizados que rodam sem a Cloudflare.
