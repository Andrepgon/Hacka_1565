> **Legado:** MVP v0 de outro produto (triagem do 1746 por WhatsApp). O site atual usa só os geradores do mapa e `static/vendor/`.

# MVP 1746 · Triagem inteligente de reclamações pelo WhatsApp

Cidadão manda **foto + frase (+ localização)** → agente classifica (**tipo/subtipo**), identifica o **órgão responsável**,
registra com **data, localização e urgência**, responde com **protocolo e prazo** e agrega em um **painel**.

## Rodar (2 min)
```bash
pip install -r requirements.txt
python3 gerar_base.py          # ~18s: cria base1746.db (250 mil chamados SINTÉTICOS + catálogo)
export ANTHROPIC_API_KEY=...   # opcional: ativa o agente com visão (Claude); sem ela, usa classificador offline
uvicorn app:app --port 8000    # painel em http://localhost:8000
python3 -m pytest tests -q     # 19 testes
```
Para WhatsApp real: crie app na Meta (WhatsApp Cloud API), aponte o webhook para `https://SEU_HOST/webhook` e preencha `.env.example`.
Para demo sem WhatsApp: use o **simulador** no painel (aceita foto, texto e pin).

## O que tem
- `catalogo.py` – 15 categorias · 106 subtipos · 31 órgãos (incl. 9 externos: 190, 193, 192, Light, Águas do Rio, Naturgy…)
- `bairros.py` – 117 bairros (centroides aproximados) · geocodificação por pin/texto
- `gerar_base.py` – base SQLite com chamados **sintéticos** (sazonalidade de chuva/verão, fins de semana, hotspots por AP)
- `agente.py` – emergências por regra (sem LLM) → Claude (visão, saída estruturada, catálogo fechado) → fallback offline
- `app.py` – webhook Meta, conversa (pede local, esclarece, deduplica, refina endereço), API e painel
- `static/painel.html` – mapa de calor, gráficos, simulador, chamados ao vivo (libs locais, funciona sem CDN)

## Limites honestos
- **Dados são sintéticos** (protocolo `SYN-…`). Taxonomia inspirada nos serviços públicos do Carioca Digital/1746; **mapeamento subtipo→órgão e prazos são aproximações a validar**.
- Dados reais: portal **Data.Rio / datalake** (chamados do 1746) — trocar a base sintética por eles é o próximo passo.
- Offline: ~84% de acerto de subtipo / ~87% de órgão em frases escritas pelos autores (otimista). Com LLM + foto deve subir; **medir com frases reais**.
- Crimes **não são competência municipal**: o agente orienta 190/Disque Denúncia e só registra o relato.
- A Prefeitura já desenvolve o assistente "E aí?" (IA generativa no WhatsApp integrada ao 1746) — posicionar o MVP como foto→classificação→roteamento + inteligência territorial.
- LGPD: telefone vira hash salgado; CPF/telefone/e-mail no texto são mascarados; fotos não são armazenadas.
