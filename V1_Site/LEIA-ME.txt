Olho na Pista - V1 do site (hackathon Builders Day)

ABRIR O SITE
  Na pasta site/:  python servir.py   ->  abre http://localhost:8000/olho_na_pista.html
  (pelo servidor local o mapa carrega o OpenStreetMap, sem chave de API)
  Login de demonstração: qualquer usuário e senha.
  Chat com o Claude (opcional): defina ANTHROPIC_API_KEY antes de rodar o servir.py.
  Sem a chave, o chat usa o agente local (regras sobre os dados).

MAPA: fundo da MapTiler com a chave do time. Antes do servir.py, defina
  PowerShell:  $env:MAPTILER_API_KEY="sua-chave"
  Sem chave, o mapa fica com fundo neutro (só a camada Satélite, da Esri, funciona).
AO VIVO: pelo servir.py, o mapa mostra também as ocorrências do backend do time no Railway
  (somente leitura; mude o endereço com RAILWAY_URL). Aberto direto do arquivo, essa camada não aparece.

TODOS OS DADOS SÃO SINTÉTICOS (simulados). Posições são aproximadas (centroide do bairro + ruído).

ESTRUTURA
  site/      template.html (código do site), build.py (gera olho_na_pista.html), servir.py, olho_na_pista.html pronto
  mvp1746/   catálogo do 1746, bairros, geradores da base, agente de triagem, API FastAPI do MVP v0, testes

REGERAR TUDO
  cd mvp1746 && pip install -r requirements.txt
  python gerar_base.py            (250 mil chamados sintéticos -> base1746.db, ~18 s)
  python gerar_ocorrencias.py     (100 mil linhas da tabela ocorrencias)
  cd ../site && python build.py   (gera olho_na_pista.html)
