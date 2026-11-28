"""Catálogo de serviços/reclamações do 1746 (Rio de Janeiro) para o MVP.

Hierarquia espelha a Resolução SEGOVI nº 86: categoria > tipo > subtipo.
ATENÇÃO: nomes de subtipos inspirados nos serviços públicos do Carioca Digital /
1746; o mapeamento subtipo->órgão e os pesos são APROXIMAÇÕES para o MVP e devem
ser validados contra o dicionário oficial (Data.Rio / datalake) antes de produção.

Linha de subtipo: (subtipo, tipo, órgão, prazo_dias, urgência 1-5, palavras-chave,
                   frases-exemplo, peso relativo, viés por AP)

Catálogo do MVP v0. gerar_base.py grava este catálogo em base1746.db, e é dele que saem a
categoria e o orgao_sugerido das ocorrências sintéticas do mapa do site (gerar_ocorrencias.py).
É separado de app.protocolos do backend (backend/data/protocolos_prefeitura.csv): o backend não lê
este arquivo.

Exporta:
    ORGAOS: sigla -> (nome, externo 0/1, contato quando externo).
    SUBTIPOS: lista de dicionários com id, categoria, tipo, subtipo, orgao, prazo_dias, urgencia,
        palavras_chave, frases, peso, vies ({"AP3": 1.3, ...}) e externo. Os ids são sequenciais a
        partir de 1, na ordem em que os subtipos aparecem neste arquivo.
    CATEGORIAS: nomes das categorias, na ordem do arquivo.
"""

# sigla -> (nome, externo?, contato quando externo)
ORGAOS = {
    "COMLURB":   ("Cia. Municipal de Limpeza Urbana", 0, ""),
    "RIOLUZ":    ("Rio-Luz (Iluminação Pública)", 0, ""),
    "SECONSERVA": ("Secretaria Municipal de Conservação", 0, ""),
    "FPJ":       ("Fundação Parques e Jardins", 0, ""),
    "SMAC":      ("Secretaria Municipal de Meio Ambiente e Clima", 0, ""),
    "RIO-AGUAS": ("Fundação Rio-Águas (Drenagem)", 0, ""),
    "CET-RIO":   ("CET-Rio (Engenharia de Tráfego)", 0, ""),
    "SMTR":      ("Secretaria Municipal de Transportes", 0, ""),
    "SEOP":      ("Secretaria de Ordem Pública", 0, ""),
    "GM-RIO":    ("Guarda Municipal", 0, ""),
    "SMU":       ("Secretaria Municipal de Urbanismo", 0, ""),
    "SMH":       ("Secretaria Municipal de Habitação", 0, ""),
    "GEO-RIO":   ("Fundação Geo-Rio (Encostas)", 0, ""),
    "DEFESA-CIVIL": ("Subsecretaria de Proteção e Defesa Civil", 0, ""),
    "IVISA-RIO": ("Vigilância Sanitária e Zoonoses (IVISA-Rio)", 0, ""),
    "SMS":       ("Secretaria Municipal de Saúde", 0, ""),
    "SMAS":      ("Secretaria Municipal de Assistência Social", 0, ""),
    "SEMESQV":   ("Sec. de Envelhecimento Saudável e Qualidade de Vida", 0, ""),
    "SME":       ("Secretaria Municipal de Educação", 0, ""),
    "SMEL":      ("Secretaria Municipal de Esportes e Lazer", 0, ""),
    "PROCON":    ("Procon Carioca", 0, ""),
    "RIO-URBE":  ("Rio-Urbe (Obras)", 0, ""),
    # Externos (não são da prefeitura): o agente registra e orienta o cidadão
    "PMERJ-190": ("Polícia Militar (externo)", 1, "190"),
    "DISQUE-DENUNCIA": ("Disque Denúncia (externo)", 1, "(21) 2253-1177"),
    "BOMBEIROS-193": ("Corpo de Bombeiros (externo)", 1, "193"),
    "SAMU-192":  ("SAMU (externo)", 1, "192"),
    "LIGHT":     ("Light - energia elétrica (concessionária)", 1, "0800 021 0196"),
    "AGUAS-DO-RIO": ("Águas do Rio - água e esgoto (concessionária)", 1, "0800 195 0195"),
    "NATURGY":   ("Naturgy - gás (concessionária)", 1, "0800 024 0197"),
    "DISQUE-100": ("Disque 100 / Conselho Tutelar (externo)", 1, "100"),
    "LIGUE-180": ("Central de Atendimento à Mulher (externo)", 1, "180"),
}

# Viés por Área de Planejamento: AP1 Centro, AP2 Zona Sul/Grande Tijuca,
# AP3 Zona Norte, AP4 Barra/Jacarepaguá, AP5 Zona Oeste.
_C = []  # lista de (categoria, [linhas])


def _cat(nome, linhas):
    """Registra uma categoria e as suas linhas de subtipo em _C."""
    _C.append((nome, linhas))


_cat("Limpeza Urbana", [
    ("Remoção de entulho e bens inservíveis", "Remoção de resíduos", "COMLURB", 5, 2,
     "entulho|sofa|colchao|guarda-roupa|geladeira|movel velho|inservivel|restos de obra|bens inservei",
     "Tem um sofá velho e entulho de obra na calçada;Preciso retirar uma geladeira quebrada da frente de casa", 20, "AP3:1.3,AP5:1.4"),
    ("Remoção de resíduos em vias públicas", "Remoção de resíduos", "COMLURB", 1, 2,
     "lixo na rua|lixo espalhado|sujeira|resto de feira|oferenda|fezes na rua|lixo acumulado na calcada",
     "Lixo espalhado na calçada depois da feira;Muita sujeira na rua, ninguém limpa", 12, "AP1:1.4"),
    ("Coleta domiciliar não realizada", "Coleta de lixo", "COMLURB", 1, 3,
     "coleta|caminhao de lixo|nao passou|lixo nao foi recolhido|lixo da porta",
     "O caminhão do lixo não passou há 3 dias;Lixo da minha rua não foi recolhido", 7, ""),
    ("Coleta seletiva não realizada", "Coleta de lixo", "COMLURB", 5, 1,
     "coleta seletiva|reciclavel|reciclagem|ecoponto",
     "A coleta seletiva não passa aqui;Ecoponto lotado de material reciclável", 1.5, "AP2:1.6"),
    ("Retirada de caçamba particular cheia", "Remoção de resíduos", "COMLURB", 3, 2,
     "cacamba|cacamba cheia|cacamba na rua",
     "Caçamba cheia há semanas na rua;Caçamba atrapalhando a passagem de pedestres", 3, "AP4:1.5,AP2:1.3"),
    ("Remoção de resíduos de poda", "Remoção de resíduos", "COMLURB", 3, 2,
     "galhos cortados|resto de poda|galhada|folhas de poda|galhos no chao apos poda",
     "Fizeram a poda e deixaram os galhos na calçada;Restos de poda de árvore sem recolher", 4, ""),
    ("Varrição e lavagem de logradouro", "Limpeza de logradouro", "COMLURB", 3, 1,
     "varricao|varrer|lavar a rua|lavagem|urina|mau cheiro na rua",
     "A rua está sem varrição há semanas;Precisa lavar a rua, cheiro forte de urina", 4, "AP1:1.8,AP2:1.2"),
    ("Limpeza de praia, areia e calçadão", "Limpeza de logradouro", "COMLURB", 1, 2,
     "praia suja|areia|calcadao sujo|lixo na praia|quiosque lixo",
     "Lixo na areia da praia depois do fim de semana;Calçadão da orla sujo", 3, "AP2:3,AP4:2.5"),
    ("Remoção de animal morto em via pública", "Remoção de resíduos", "COMLURB", 1, 3,
     "animal morto|cachorro morto|gato morto|carcaca|cavalo morto",
     "Tem um cachorro morto na pista;Carcaça de animal na calçada fedendo", 2, "AP5:1.5"),
    ("Capina e roçada de vias", "Limpeza de logradouro", "COMLURB", 10, 1,
     "mato alto|capina|rocada|mato na calcada|vegetacao alta",
     "O mato está altíssimo na calçada;Precisa de capina na rua inteira", 5, "AP5:1.8,AP4:1.4"),
    ("Lixeira pública danificada ou ausente", "Mobiliário urbano", "COMLURB", 15, 1,
     "lixeira|cesto de lixo|lixeira quebrada|sem lixeira",
     "A lixeira do ponto de ônibus foi roubada;Precisa instalar lixeira na praça", 1.5, ""),
    ("Descarte irregular de lixo (ponto viciado)", "Fiscalização de limpeza", "COMLURB", 7, 2,
     "ponto de lixo|descarte irregular|lixao|jogam lixo|despejo irregular|lixo clandestino",
     "Estão jogando lixo num terreno da esquina todo dia;Virou lixão aqui perto", 3, "AP5:1.6,AP3:1.3"),
    ("Limpeza de terreno baldio sujo", "Fiscalização de limpeza", "SEOP", 15, 1,
     "terreno baldio|terreno sujo|terreno abandonado com lixo|matagal",
     "Terreno baldio cheio de mato e lixo;Terreno abandonado virou depósito de lixo", 2.5, "AP5:1.5"),
])

_cat("Vias e Pavimentação", [
    ("Reparo de buraco, deformação ou afundamento na pista", "Pavimentação", "SECONSERVA", 7, 3,
     "buraco|cratera|asfalto|afundamento|tapa-buraco|tapa buraco|pista esburacada|deformacao",
     "Tem um buraco enorme na rua que já estragou meu pneu;Afundamento do asfalto na esquina", 16, "AP3:1.3,AP5:1.3"),
    ("Reparo de buraco ou calçada danificada", "Calçadas", "SECONSERVA", 15, 2,
     "calcada quebrada|buraco na calcada|calcada esburacada|calcada danificada|piso quebrado",
     "A calçada está toda quebrada e já vi gente tropeçar;Buraco na calçada em frente à escola", 5, "AP2:1.3,AP1:1.3"),
    ("Fiscalização de obras de concessionárias", "Fiscalização de obras", "SECONSERVA", 15, 2,
     "obra da light|obra da cedae|obra da naturgy|obra de concessionaria|aberto pela cedae|reparo mal feito|remendo",
     "A Cedae abriu a rua e nunca fechou direito;Obra da Naturgy deixou a pista desnivelada", 3, ""),
    ("Tampão de bueiro faltando, afundado ou quebrado", "Drenagem", "RIO-AGUAS", 3, 4,
     "tampao|tampa de bueiro|bueiro aberto|bueiro sem tampa|boca de lobo aberta",
     "Bueiro sem tampa no meio da rua, perigoso;Tampa do bueiro afundada", 4, "AP1:1.4"),
    ("Pavimentação de rua sem asfalto", "Pavimentação", "SECONSERVA", 30, 1,
     "rua de terra|sem asfalto|sem pavimentacao|pavimentar|rua sem calcamento",
     "Nossa rua é de terra e vira lama com chuva;Pedimos pavimentação da rua", 2, "AP5:3,AP4:1.5"),
    ("Reparo de meio-fio e sarjeta", "Pavimentação", "SECONSERVA", 15, 1,
     "meio-fio|meio fio|sarjeta|guia da calcada",
     "O meio-fio da esquina está quebrado;Sarjeta afundada acumulando água", 2, ""),
    ("Reparo de ponte, passarela ou viaduto", "Obras de arte", "SECONSERVA", 15, 3,
     "passarela|ponte|viaduto|escada da passarela|corrimao quebrado",
     "A passarela está com o piso solto;Ponte sobre o canal com buraco no deck", 1.2, ""),
    ("Reparação pós-destoca", "Calçadas", "COMLURB", 5, 2,
     "pos-destoca|destoca|buraco do toco|raiz retirada|toco de arvore",
     "Tiraram o toco da árvore e deixaram um buraco na calçada;Buraco onde era a árvore", 1.5, ""),
    ("Reparo de ciclovia ou ciclofaixa", "Mobilidade ativa", "SECONSERVA", 15, 2,
     "ciclovia|ciclofaixa|buraco na ciclovia|ciclovia danificada",
     "Ciclovia cheia de buracos e perigosa;Trecho da ciclofaixa sem pintura e quebrado", 1.5, "AP2:2,AP4:2"),
    ("Escadaria ou contenção em comunidade danificada", "Obras em comunidades", "GEO-RIO", 20, 3,
     "escadaria|escada do morro|contencao|muro de arrimo|beco|viela",
     "A escadaria do morro está com degraus quebrados;Muro de arrimo da viela rachado", 1.5, "AP3:1.5"),
])

_cat("Iluminação Pública", [
    ("Reparo de luminária apagada ou piscando", "Iluminação", "RIOLUZ", 7, 2,
     "luminaria|poste apagado|rua escura|lampada queimada|poste sem luz|iluminacao|luz apagada|poste piscando",
     "O poste da minha rua está apagado há uma semana;Rua totalmente escura, medo de assalto", 18, "AP3:1.3,AP5:1.3"),
    ("Luminária acesa durante o dia", "Iluminação", "RIOLUZ", 10, 1,
     "luz acesa de dia|poste aceso dia|luminaria acesa dia",
     "Os postes ficam acesos o dia inteiro;Luz acesa de dia gastando energia", 2, ""),
    ("Reparo de tampão ou poste danificado ou fora de prumo", "Iluminação", "RIOLUZ", 10, 3,
     "poste caido|poste inclinado|poste torto|fora de prumo|poste batido|poste quebrado",
     "Poste inclinado prestes a cair;Carro bateu e o poste ficou torto", 2.5, ""),
    ("Fiação exposta ou cabo caído", "Rede elétrica", "LIGHT", 1, 5,
     "fio caido|cabo solto|fiacao exposta|fio partido|choque|fio no chao|cabo energizado",
     "Tem um fio caído na calçada soltando faíscas;Cabo de energia no chão da rua", 3, ""),
    ("Instalação de iluminação em via, praça ou quadra", "Iluminação", "RIOLUZ", 30, 1,
     "falta iluminacao|instalar poste|nao tem poste|praca escura|quadra sem luz|pedido de iluminacao",
     "Nossa praça não tem iluminação nenhuma;Pedimos instalação de poste na rua nova", 2.5, "AP5:1.8"),
    ("Falta de energia elétrica", "Rede elétrica", "LIGHT", 1, 3,
     "sem luz em casa|apagao|falta de energia|queda de energia",
     "Estamos sem energia desde ontem à noite;Apagão no quarteirão inteiro", 3, ""),
])

_cat("Árvores e Áreas Verdes", [
    ("Poda de árvore em vias públicas", "Manejo arbóreo", "FPJ", 30, 2,
     "poda|galhos|arvore grande|arvore tocando fio|galhos na fiacao|arvore encobrindo",
     "Galhos da árvore estão batendo na fiação;Preciso de poda na árvore da calçada", 10, "AP2:1.3,AP3:1.2"),
    ("Queda de árvore ou galho grande", "Manejo arbóreo", "COMLURB", 1, 5,
     "arvore caiu|arvore caida|galho caiu|queda de arvore|tronco na pista|arvore bloqueando",
     "Uma árvore caiu e fechou a rua;Galho enorme caiu em cima dos carros", 4, "AP2:1.5,AP3:1.2"),
    ("Árvore com risco de queda", "Manejo arbóreo", "FPJ", 7, 4,
     "risco de queda|arvore podre|arvore inclinada|arvore ocada|arvore doente|arvore seca",
     "Árvore velha e inclinada, risco de cair na casa;Árvore seca ameaçando cair na calçada", 4, "AP2:1.4"),
    ("Remoção de árvore morta", "Manejo arbóreo", "FPJ", 30, 2,
     "arvore morta|arvore seca morta|remover arvore|retirar arvore",
     "Árvore morta há meses na praça;Preciso remover uma árvore morta da calçada", 2, ""),
    ("Plantio de árvore", "Manejo arbóreo", "FPJ", 60, 1,
     "plantar arvore|plantio|muda de arvore|arborizacao",
     "Gostaria que plantassem árvores na nossa rua;Pedido de plantio de muda na calçada", 1.5, "AP5:1.5"),
    ("Manutenção de praça, jardim ou canteiro", "Áreas verdes", "FPJ", 15, 1,
     "praca abandonada|jardim|canteiro|gramado|manutencao da praca|praca suja",
     "A praça está abandonada, mato e lixo;Canteiro central sem manutenção", 3, ""),
    ("Equipamento de praça ou playground danificado", "Áreas verdes", "FPJ", 15, 2,
     "playground|balanco quebrado|brinquedo quebrado|banco da praca|academia da praca|escorregador",
     "O balanço do parquinho está quebrado;Aparelho da academia da praça enferrujado", 2, ""),
    ("Corte irregular de árvore", "Fiscalização ambiental", "SMAC", 10, 3,
     "cortando arvore|corte de arvore|derrubaram arvore|arvore cortada sem autorizacao|corte ilegal",
     "Estão cortando uma árvore na calçada sem autorização;Derrubaram árvores do terreno ao lado", 1.5, ""),
])

_cat("Trânsito e Transporte", [
    ("Fiscalização de estacionamento irregular", "Estacionamento", "CET-RIO", 3, 2,
     "estacionamento irregular|carro estacionado|bloqueando garagem|carro na calcada|estacionado em fila dupla|fila dupla|vaga proibida|carro na faixa de pedestre|bloqueando a entrada",
     "Carro bloqueando a minha garagem;Veículo estacionado na calçada, pedestres na rua", 14, "AP1:1.5,AP2:1.4"),
    ("Veículo abandonado em via pública", "Estacionamento", "SEOP", 15, 1,
     "carro abandonado|veiculo abandonado|sucata|carro parado ha meses|carcaca de carro",
     "Carro abandonado há meses acumulando lixo;Sucata de veículo ocupando a vaga", 3, "AP3:1.4"),
    ("Semáforo apagado ou com defeito", "Sinalização", "CET-RIO", 1, 4,
     "semaforo|sinal apagado|sinaleira|farol quebrado|sinal de transito|semaforo piscando",
     "O semáforo do cruzamento está apagado, quase bateram;Sinal de pedestres não funciona", 5, ""),
    ("Sinalização horizontal ou vertical danificada ou ausente", "Sinalização", "CET-RIO", 10, 2,
     "placa|sinalizacao|faixa apagada|tinta no chao|placa caida|placa de transito|pintura da pista",
     "Placa de pare caída na esquina;A sinalização da pista está toda apagada", 4, ""),
    ("Faixa de pedestres apagada ou inexistente", "Sinalização", "CET-RIO", 15, 3,
     "faixa de pedestres|faixa de pedestre|travessia|faixa de seguranca|escola sem faixa",
     "Faixa de pedestre em frente à escola sumiu;Precisa de faixa na avenida, travessia perigosa", 2.5, ""),
    ("Solicitação de lombada ou redutor de velocidade", "Engenharia de tráfego", "CET-RIO", 30, 2,
     "lombada|redutor de velocidade|velocidade|quebra-molas|quebra molas|radar",
     "Carros passam correndo, precisamos de lombada;Pedido de quebra-molas perto da creche", 3, "AP5:1.3"),
    ("Reclamação de linha de ônibus (atraso, lotação, itinerário)", "Ônibus", "SMTR", 10, 2,
     "onibus atrasado|linha de onibus|onibus lotado|onibus nao passa|demora onibus|onibus sumiu|itinerario",
     "O ônibus 485 está demorando mais de uma hora;Linha lotada e sem horários", 7, "AP5:1.5,AP3:1.3"),
    ("Reclamação de motorista ou cobrador de ônibus", "Ônibus", "SMTR", 10, 2,
     "motorista de onibus|cobrador|motorista grosseiro|nao parou no ponto|passou direto|dirigindo mal",
     "Motorista do ônibus passou direto no ponto;Cobrador foi grosseiro com idosa", 3, ""),
    ("Ocorrência no BRT (estação, veículo, atraso)", "BRT", "SMTR", 10, 2,
     "brt|estacao do brt|articulado|brt lotado|porta do brt",
     "BRT quebrou e ficou parado na Transcarioca;Estação do BRT com catraca quebrada", 3, "AP5:1.4,AP4:1.5"),
    ("Ponto de ônibus danificado ou sem abrigo", "Mobiliário urbano", "SMTR", 20, 1,
     "ponto de onibus|abrigo|cobertura do ponto|banco do ponto",
     "O ponto de ônibus está sem cobertura;Abrigo destruído, pessoas na chuva", 2, ""),
    ("Transporte irregular (van, moto-táxi, lotação)", "Transporte clandestino", "SMTR", 15, 2,
     "van clandestina|mototaxi|kombi|lotacao irregular|transporte pirata|transporte clandestino",
     "Vans clandestinas lotando o ponto;Mototáxi sem identificação na praça", 2, "AP5:1.5"),
    ("Vaga de idoso ou pessoa com deficiência ocupada irregularmente", "Estacionamento", "CET-RIO", 5, 1,
     "vaga de idoso|vaga de deficiente|vaga pcd|vaga especial",
     "Carro sem credencial na vaga de idoso;Vaga de cadeirante sempre ocupada", 1.5, ""),
    ("Semáforo ou travessia sem tempo para pedestres", "Sinalização", "CET-RIO", 15, 2,
     "tempo do semaforo|semaforo pedestre|tempo de travessia curto",
     "O tempo de travessia para pedestres é curtíssimo;Semáforo fecha antes do idoso atravessar", 1, ""),
])

_cat("Ordem Pública", [
    ("Fiscalização de comércio ambulante", "Ambulantes", "SEOP", 5, 1,
     "ambulante|camelo|vendedor ambulante|barraca na rua|comercio irregular na calcada|carrinho de lanche",
     "Muitos ambulantes ocupando a calçada;Barracas irregulares na saída do metrô", 7, "AP1:2.5,AP2:1.8"),
    ("Ocupação irregular de área pública por estabelecimento", "Ocupação do espaço público", "SEOP", 7, 1,
     "mesas na calcada|cadeiras na calcada|bar na calcada|restaurante ocupando|calcada ocupada|ocupacao da calcada|araras",
     "O bar ocupou toda a calçada com mesas;Loja colocou mercadoria na calçada, pedestres na rua", 5, "AP2:1.8,AP1:1.5"),
    ("Perturbação do sossego (som alto, festas, bares)", "Perturbação do sossego", "SEOP", 3, 2,
     "barulho|som alto|musica alta|sossego|festa|pancadao|bar barulhento|barulheira|ruido|vizinho barulhento",
     "Som altíssimo de madrugada no bar da esquina;Festa com música alta todo fim de semana", 9, "AP2:1.6,AP1:1.5"),
    ("Pichação, grafite irregular ou cartazes", "Poluição visual", "SEOP", 15, 1,
     "pichacao|pixacao|cartaz colado|lambe-lambe|propaganda irregular|faixa irregular|outdoor",
     "Pichação em toda a fachada do prédio histórico;Cartazes colados em postes e muros", 2.5, "AP1:2"),
    ("Dano ao patrimônio público ou vandalismo", "Patrimônio público", "GM-RIO", 5, 3,
     "vandalismo|depredacao|quebraram|patrimonio publico|destruiram|furto de fiacao|roubo de cabo|furto de tampa",
     "Vandalizaram o ponto de ônibus;Roubaram os cabos do poste e a praça ficou sem luz", 3, ""),
    ("Guardador de carro irregular (flanelinha)", "Fiscalização de rua", "SEOP", 5, 1,
     "flanelinha|guardador|cobrando estacionamento|cobram para estacionar|vigia de carro",
     "Flanelinhas cobrando à força para estacionar;Guardador de carro agressivo na porta da casa de show", 2, "AP2:1.5,AP1:1.5"),
    ("Ocupação irregular de terreno ou área pública (invasão)", "Ocupação do solo", "SEOP", 15, 2,
     "invasao|ocupacao irregular|barraco novo|construindo em terreno publico|invadiram|grilagem",
     "Invadiram o terreno ao lado da praça e estão construindo;Barracos novos numa área pública", 2, "AP5:1.8"),
    ("Estabelecimento funcionando sem licença ou fora do horário", "Fiscalização comercial", "SEOP", 10, 1,
     "sem alvara|sem licenca|funcionando irregular|fora do horario|estabelecimento irregular|bar sem alvara",
     "Bar funciona sem alvará e até de madrugada;Loja vende sem licença na rua", 2.5, ""),
    ("Aglomeração ou evento irregular", "Fiscalização de eventos", "SEOP", 1, 2,
     "aglomeracao|evento clandestino|baile funk|bloco sem autorizacao|rave|evento irregular",
     "Aglomeração enorme na rua com som alto;Bloco de rua sem autorização fechando a pista", 2.5, "AP2:1.3"),
    ("Feira livre irregular", "Fiscalização comercial", "SEOP", 10, 1,
     "feira livre|feira irregular|barraca de feira|feirante",
     "Feira montada fora do horário e bloqueando a rua;Feirantes irregulares na praça", 1, ""),
])

_cat("Segurança e Crimes (encaminhamento)", [
    ("Violência ou crime em andamento", "Emergência policial", "PMERJ-190", 0, 5,
     "assalto|roubo|estao roubando|tiroteio|tiros|arma|ameaca|sequestro|violencia em andamento|agressao|briga com faca|esfaqueado|baleado",
     "Estão assaltando uma loja agora;Ouvi tiros na rua, tem gente ferida", 3, ""),
    ("Furto ou roubo já ocorrido (orientação para registro)", "Crimes", "PMERJ-190", 0, 3,
     "furtaram|furtaram meu|roubaram meu|furto|roubo de celular|roubo de carro|assaltaram ontem",
     "Roubaram meu celular ontem na praça;Furtaram minha bicicleta na frente de casa", 3, "AP1:1.5"),
    ("Tráfico ou uso de drogas em via pública (denúncia)", "Denúncia", "DISQUE-DENUNCIA", 0, 3,
     "trafico|drogas|boca de fumo|usuarios de drogas|cracolandia|venda de drogas|fumando maconha",
     "Venda de drogas aberta na esquina da escola;Usuários de crack concentrados na praça", 2.5, "AP3:1.5,AP1:1.3"),
    ("Violência doméstica ou contra a mulher", "Proteção", "LIGUE-180", 0, 5,
     "violencia domestica|agredida|marido bate|meu companheiro me|lei maria da penha|vizinha apanhando",
     "Meu vizinho está batendo na mulher dele agora;Sofro agressões do meu companheiro", 1.5, ""),
    ("Violência ou abandono de criança e adolescente", "Proteção", "DISQUE-100", 1, 5,
     "crianca maltratada|abuso infantil|crianca sozinha|crianca apanhando|trabalho infantil|maus-tratos crianca",
     "Criança sendo agredida pelos pais no prédio;Criança pequena sozinha na rua a noite toda", 1, ""),
    ("Maus-tratos a pessoa idosa, abandono ou autonegligência", "Proteção", "SEMESQV", 15, 3,
     "idoso abandonado|maus-tratos idoso|idosa sozinha|negligencia idoso|idoso em situacao de risco",
     "Vizinha idosa vive sozinha sem comida;Idoso sendo maltratado pela família", 1.5, ""),
    ("Perturbação grave ou comportamento suspeito (acionar Guarda)", "Segurança preventiva", "GM-RIO", 1, 3,
     "suspeito|rondando|pessoa estranha|invasao de escola|ronda da guarda|guarda municipal",
     "Pessoa suspeita rondando a creche;Pedido de ronda da Guarda Municipal na praça", 2, ""),
])

_cat("Meio Ambiente e Animais", [
    ("Resgate de animal silvestre", "Fauna", "SMAC", 3, 2,
     "jacare|cobra|macaco|sagui|gamba|ave ferida|animal silvestre|tucano|capivara|bicho do mato|ouriço",
     "Tem uma cobra no quintal de casa;Sagui ferido caído na calçada", 4, "AP4:2,AP2:1.5"),
    ("Maus-tratos a animais", "Fauna", "SMAC", 3, 3,
     "maus-tratos|maltratando|cachorro acorrentado|animal agredido|abandonaram o cachorro|espancando|cavalo maltratado|carroca",
     "Cachorro acorrentado sem água e comida;Vizinho espanca o cachorro", 4, ""),
    ("Animal abandonado ou solto na via (cães, gatos, equinos)", "Zoonoses", "IVISA-RIO", 5, 2,
     "cachorro de rua|animal solto|cavalo solto|gato abandonado|cachorros soltos|cao de rua|cavalo na pista",
     "Cavalo solto na pista da avenida;Matilha de cachorros de rua assustando moradores", 4, "AP5:1.8"),
    ("Poluição do ar, fumaça ou queimada", "Poluição", "SMAC", 5, 3,
     "fumaca|queimada|poluicao do ar|cheiro de queimado|fogueira|queimando lixo|queimando mato",
     "Estão queimando lixo no terreno e a fumaça entra em casa;Queimada no morro, fumaça densa", 3, "AP5:1.5"),
    ("Poluição de rio, lagoa ou praia (esgoto, óleo, mortandade)", "Poluição", "SMAC", 5, 3,
     "rio poluido|esgoto na praia|lagoa suja|oleo na agua|peixes mortos|mancha na agua|praia impropria|rio fedendo",
     "Esgoto escorrendo na areia da praia;Peixes mortos na lagoa", 2.5, "AP4:1.5,AP2:1.5"),
    ("Desmatamento ou construção irregular em área de proteção ambiental", "Fiscalização ambiental", "SMAC", 15, 3,
     "desmatamento|area de preservacao|apa|construcao em area verde|mata atlantica|desmatando|aterro irregular|manguezal",
     "Estão desmatando um trecho de mata atlântica;Aterro irregular em área de manguezal", 1.5, "AP4:2,AP5:2"),
    ("Incêndio florestal ou em vegetação", "Emergência ambiental", "BOMBEIROS-193", 0, 5,
     "incendio|fogo no mato|fogo na mata|pegando fogo|incendio florestal|fogo no morro",
     "O morro está pegando fogo;Fogo na vegetação perto das casas", 1.2, "AP5:1.4"),
])

_cat("Saúde e Vigilância Sanitária", [
    ("Foco de mosquito (dengue, zika, chikungunya)", "Vigilância ambiental", "IVISA-RIO", 7, 3,
     "dengue|aedes|agua parada|pneu com agua|foco de mosquito|mosquito|piscina abandonada|larva|caixa dagua aberta",
     "Piscina abandonada com água parada cheia de larvas;Muitos pneus acumulando água no terreno", 6, "AP3:1.3,AP5:1.3"),
    ("Infestação de ratos ou roedores", "Pragas urbanas", "IVISA-RIO", 7, 2,
     "rato|ratos|roedor|ratazana|infestacao de ratos|tem rato",
     "Ratos saindo do bueiro toda noite;Infestação de ratazanas no terreno vizinho", 4, "AP1:1.5"),
    ("Pragas urbanas (baratas, escorpiões, pombos, caramujos)", "Pragas urbanas", "IVISA-RIO", 10, 2,
     "barata|escorpiao|caramujo|pombos|morcego|abelhas|colmeia|marimbondo|enxame|pulgas|carrapato",
     "Escorpiões aparecendo na rua;Colmeia de abelhas na marquise do prédio", 2.5, ""),
    ("Estabelecimento de alimentos sem higiene", "Vigilância sanitária", "IVISA-RIO", 10, 2,
     "intoxicacao|comida estragada|restaurante sujo|sem higiene|vencido|barata no restaurante|manipulacao de alimentos",
     "Restaurante com baratas na cozinha;Mercado vendendo produtos vencidos", 3, ""),
    ("Imóvel com acúmulo de lixo, animais ou insalubridade", "Vigilância sanitária", "IVISA-RIO", 15, 2,
     "acumulador|casa suja|imovel insalubre|lixo dentro de casa|casa abandonada com bichos|insalubre",
     "Vizinho acumula lixo e entulho dentro do imóvel;Casa abandonada cheia de ratos e mosquitos", 2, ""),
    ("Reclamação de unidade de saúde (UPA, clínica da família, hospital municipal)", "Atendimento de saúde", "SMS", 10, 2,
     "upa|clinica da familia|hospital|posto de saude|fila no hospital|medico|sem atendimento|falta de remedio|demora no atendimento",
     "Fila de 6 horas na UPA sem médico;Clínica da Família sem remédio básico", 4, "AP5:1.4,AP3:1.3"),
    ("Pessoa em surto ou emergência de saúde na rua", "Emergência de saúde", "SAMU-192", 0, 5,
     "desmaiou|caido na rua|infarto|sangrando|surto|convulsao|inconsciente|passando mal",
     "Homem caído e inconsciente na calçada;Pessoa em surto gritando e agredindo na rua", 1.5, ""),
])

_cat("Água, Esgoto e Drenagem", [
    ("Vazamento de água na via pública", "Água", "AGUAS-DO-RIO", 1, 3,
     "vazamento de agua|cano estourado|agua jorrando|adutora|vazando agua|rua alagada de agua limpa",
     "Cano estourado jorrando água na rua há dois dias;Vazamento enorme na calçada", 5, ""),
    ("Esgoto a céu aberto ou extravasando", "Esgoto", "AGUAS-DO-RIO", 2, 3,
     "esgoto|esgoto a ceu aberto|fossa|mau cheiro de esgoto|esgoto na rua|valao|esgoto estourado|transbordando esgoto",
     "Esgoto correndo na rua e mau cheiro;Esgoto extravasando de tampa de bueiro", 6, "AP5:1.5,AP3:1.3"),
    ("Bueiro ou galeria entupido", "Drenagem", "RIO-AGUAS", 5, 3,
     "bueiro entupido|boca de lobo entupida|ralo entupido|galeria entupida|ralo|alagando quando chove|entupimento",
     "O bueiro está entupido e a rua alaga quando chove;Ralo da esquina cheio de lixo", 8, "AP3:1.3"),
    ("Alagamento ou enchente", "Drenagem", "RIO-AGUAS", 1, 4,
     "alagamento|enchente|alagou|inundacao|rua alagada|agua subindo|transbordou",
     "A rua alagou totalmente e há carros ilhados;Água subindo na calçada, risco de entrar nas casas", 4, "AP3:1.5,AP4:1.3"),
    ("Limpeza de rio, canal ou córrego (assoreamento, lixo)", "Drenagem", "RIO-AGUAS", 10, 2,
     "canal sujo|rio assoreado|corrego|desassoreamento|canal com lixo|rio cheio de lixo",
     "Canal cheio de lixo e sedimento transbordando;Córrego assoreado perto das casas", 3, "AP3:1.5,AP5:1.5"),
    ("Falta de água", "Água", "AGUAS-DO-RIO", 1, 3,
     "falta de agua|sem agua|torneira seca|agua nao chega|agua suja na torneira|agua barrenta",
     "Estamos sem água há três dias;Água chegando barrenta nas torneiras", 4, "AP5:1.4"),
    ("Vazamento de gás", "Gás", "NATURGY", 0, 5,
     "vazamento de gas|cheiro de gas|gas vazando|gas encanado",
     "Cheiro forte de gás na calçada do prédio;Vazamento de gás encanado na rua", 1.2, ""),
])

_cat("Defesa Civil e Áreas de Risco", [
    ("Risco de deslizamento ou queda de encosta", "Encostas", "GEO-RIO", 3, 5,
     "deslizamento|encosta|barreira|queda de barreira|talude|pedra solta|deslizou|risco de desabar o morro|rocha",
     "A barreira atrás de casa está rachando e escorregando;Pedras soltas do morro caindo na rua", 2.5, "AP2:1.5,AP3:1.5"),
    ("Imóvel com risco de desabamento", "Edificações em risco", "DEFESA-CIVIL", 3, 5,
     "risco de desabamento|desabando|imovel rachado|predio rachado|parede rachada|desabamento|marquise|fachada caindo|laje",
     "O prédio vizinho com rachaduras enormes, pode desabar;Marquise com pedaços caindo na calçada", 3, "AP1:2"),
    ("Vistoria de imóvel após chuva ou evento", "Edificações em risco", "DEFESA-CIVIL", 5, 4,
     "vistoria|infiltracao grave|apos a chuva|casa danificada pela chuva|desalojado",
     "Chuva destruiu parte do telhado, preciso de vistoria;Parede cedeu depois da tempestade", 2, "AP3:1.4"),
    ("Sirene de alerta com defeito ou ausente", "Alerta", "DEFESA-CIVIL", 15, 3,
     "sirene|alerta de chuva|sirene nao tocou|sirene quebrada",
     "A sirene da comunidade não tocou na última chuva;Precisamos de sirene de alerta no morro", 1, "AP3:1.5"),
])

_cat("Habitação e Urbanismo", [
    ("Fiscalização de obra irregular em imóvel privado", "Fiscalização de obras", "SMU", 15, 2,
     "obra irregular|obra sem licenca|construcao irregular|andar a mais|puxadinho|obra clandestina|obra sem alvara|predio sendo construido",
     "Estão construindo mais dois andares sem licença;Obra clandestina com barulho de madrugada", 5, "AP3:1.2,AP5:1.5"),
    ("Fiscalização de obra em comunidade ou AEIS", "Fiscalização de obras", "SMH", 15, 2,
     "obra em comunidade|obra na favela|construcao em comunidade|avanco de construcao|obra em aeis",
     "Construções novas avançando sobre a mata na comunidade;Obra irregular em beco da comunidade", 2, "AP3:1.5,AP2:1.3"),
    ("Imóvel abandonado ou em ruínas", "Edificações em risco", "SMU", 20, 2,
     "imovel abandonado|casa abandonada|ruina|predio abandonado|terreno com casa caindo|casarao",
     "Casarão abandonado virou ponto de usuários e lixo;Prédio em ruínas na esquina", 3, "AP1:2.5"),
    ("Material de construção ou entulho de obra na calçada", "Ocupação do espaço público", "SEOP", 3, 1,
     "areia na calcada|material de construcao|tijolos na calcada|obra bloqueando a calcada|entulho de obra na calcada",
     "Obra deixou areia e tijolo na calçada o mês inteiro;Material de construção bloqueando a passagem", 3, "AP4:1.5"),
    ("Pedido de obra pública ou infraestrutura (informação e solicitação)", "Obras públicas", "RIO-URBE", 30, 1,
     "pedido de obra|quero uma quadra|construir praca|pedido de infraestrutura|obra publica",
     "Gostaria de solicitar a construção de uma quadra no bairro;Pedido de urbanização da área", 1, "AP5:1.5"),
])

_cat("Assistência Social", [
    ("Abordagem de pessoa em situação de rua", "Acolhimento", "SMAS", 3, 2,
     "situacao de rua|morador de rua|dormindo na rua|mendigo|pessoa na rua|pessoas dormindo|acampamento na calcada|barraca de morador de rua",
     "Pessoa em situação de rua passando fome e frio na praça;Idoso dormindo na calçada em frente ao prédio", 5, "AP1:2.5,AP2:1.5"),
    ("Criança ou adolescente em situação de rua", "Acolhimento", "SMAS", 2, 4,
     "crianca na rua|menor na rua|menino de rua|adolescente na rua|pedindo esmola crianca|crianca no sinal",
     "Crianças pedindo dinheiro no sinal à noite;Adolescente dormindo na rua há dias", 2, "AP1:1.8"),
    ("Cadastro e benefícios (CadÚnico, Bolsa Família, Cartão Família Carioca)", "Benefícios", "SMAS", 10, 1,
     "cadunico|bolsa familia|familia carioca|beneficio|cras|cadastro unico|auxilio",
     "Meu benefício foi cortado, preciso de informação no CRAS;Como faço o CadÚnico", 2.5, "AP5:1.4,AP3:1.3"),
])

_cat("Educação, Esporte e Lazer", [
    ("Reclamação de escola ou creche municipal (estrutura, merenda, falta de professor)", "Educação", "SME", 10, 2,
     "escola|creche|merenda|professor|sala de aula|falta de professor|escola municipal|aula",
     "A escola está sem professor de matemática há meses;Merenda estragada na creche", 4, "AP5:1.3"),
    ("Solicitação de vaga em creche ou escola municipal", "Educação", "SME", 15, 1,
     "vaga|vaga na creche|matricula|vaga em escola|fila da creche",
     "Preciso de vaga na creche perto de casa;Não consegui matrícula para meu filho", 3.5, "AP5:1.5,AP3:1.3"),
    ("Quadra, campo ou equipamento esportivo danificado", "Esporte e lazer", "SMEL", 15, 1,
     "quadra|campo de futebol|vila olimpica|piscina publica|quadra quebrada|equipamento esportivo",
     "Quadra da comunidade sem rede e com piso quebrado;Vila olímpica fechada há meses", 1.5, ""),
])

_cat("Consumidor e Acessibilidade", [
    ("Reclamação de consumo, preço abusivo ou propaganda enganosa", "Consumidor", "PROCON", 10, 1,
     "procon|preco abusivo|propaganda enganosa|cobranca indevida|produto com defeito|golpe|consumidor|loja nao devolveu",
     "Loja vendeu produto com defeito e não troca;Cobrança indevida no cartão pelo estabelecimento", 2.5, ""),
    ("Rampa de acessibilidade ausente ou piso tátil danificado", "Acessibilidade", "SECONSERVA", 20, 1,
     "rampa|cadeirante|acessibilidade|piso tatil|deficiente visual|calcada sem rampa|rampa quebrada",
     "Esquina sem rampa, cadeirante não consegue atravessar;Piso tátil quebrado na entrada do metrô", 2, "AP2:1.3"),
    ("Calçada obstruída (postes, lixeiras, mesas, carros)", "Acessibilidade", "SEOP", 7, 1,
     "calcada obstruida|calcada bloqueada|nao da para passar na calcada|obstaculo na calcada|poste no meio da calcada",
     "Calçada bloqueada por entulho e carros, pessoas andam na pista;Poste no meio da calçada impede cadeira de rodas", 2, ""),
])


def _flatten():
    """Transforma as linhas de _C na lista SUBTIPOS e a devolve.

    Dá ids sequenciais a partir de 1, separa palavras-chave por "|" e frases por ";", converte o viés
    "AP3:1.3,AP5:1.4" em {"AP3": 1.3, "AP5": 1.4} e copia de ORGAOS se o órgão é externo.

    Raises:
        KeyError: Um subtipo cita órgão que não está em ORGAOS (acontece já no import).
    """
    out = []
    sid = 1
    for cat, linhas in _C:
        for (sub, tipo, org, prazo, urg, kw, frases, peso, vies) in linhas:
            bias = {}
            for par in filter(None, vies.split(",")):
                k, v = par.split(":")
                bias[k] = float(v)
            out.append(dict(
                id=sid, categoria=cat, tipo=tipo, subtipo=sub, orgao=org,
                prazo_dias=prazo, urgencia=urg,
                palavras_chave=[k.strip() for k in kw.split("|") if k.strip()],
                frases=[f.strip() for f in frases.split(";") if f.strip()],
                peso=float(peso), vies=bias,
                externo=ORGAOS[org][1],
            ))
            sid += 1
    return out


SUBTIPOS = _flatten()
CATEGORIAS = [c for c, _ in _C]

if __name__ == "__main__":
    print(len(CATEGORIAS), "categorias,", len(SUBTIPOS), "subtipos,", len(ORGAOS), "órgãos")
    faltando = {s["orgao"] for s in SUBTIPOS} - set(ORGAOS)
    assert not faltando, faltando
