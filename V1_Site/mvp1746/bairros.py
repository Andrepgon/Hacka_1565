"""Bairros do Rio de Janeiro (centroides APROXIMADOS, população relativa aproximada).

Uso: geocodificação aproximada (bairro mais próximo) e geração de dados sintéticos.
gerar_base.py usa BAIRROS para sortear os pontos sintéticos que chegam ao mapa do site; app.py,
agente.py, ruas_reais.py, carregar_dados_reais.py e os testes também importam este módulo.
Para produção, substituir pelos limites oficiais (Data.Rio: limite de bairros) e
usar geocodificação de endereço real.
AP: 1 Centro | 2 Zona Sul/Grande Tijuca | 3 Zona Norte | 4 Barra/Jacarepaguá | 5 Zona Oeste
"""
import math
import re
import unicodedata

# (nome, AP, região, lat, lon, população aprox. em milhares, dispersão em graus)
BAIRROS = [
    # AP1 - Centro
    ("Centro", 1, "Centro", -22.9068, -43.1800, 41, .006), ("Lapa", 1, "Centro", -22.9130, -43.1800, 10, .003),
    ("Santo Cristo", 1, "Centro", -22.8980, -43.1950, 12, .004), ("Gamboa", 1, "Centro", -22.8970, -43.1900, 10, .003),
    ("Saúde", 1, "Centro", -22.8970, -43.1840, 10, .003), ("Cidade Nova", 1, "Centro", -22.9100, -43.2060, 5, .004),
    ("Estácio", 1, "Centro", -22.9140, -43.2120, 19, .004), ("Catumbi", 1, "Centro", -22.9150, -43.2020, 11, .003),
    ("Rio Comprido", 1, "Centro", -22.9220, -43.2120, 43, .005), ("Santa Teresa", 1, "Centro", -22.9220, -43.1890, 41, .006),
    ("São Cristóvão", 1, "Centro", -22.8980, -43.2230, 26, .005), ("Paquetá", 1, "Centro", -22.7600, -43.1070, 3, .004),
    # AP2 - Zona Sul
    ("Copacabana", 2, "Zona Sul", -22.9711, -43.1863, 147, .006), ("Ipanema", 2, "Zona Sul", -22.9838, -43.2096, 42, .004),
    ("Leblon", 2, "Zona Sul", -22.9847, -43.2240, 46, .004), ("Botafogo", 2, "Zona Sul", -22.9511, -43.1816, 82, .006),
    ("Flamengo", 2, "Zona Sul", -22.9330, -43.1760, 50, .005), ("Laranjeiras", 2, "Zona Sul", -22.9370, -43.1890, 45, .005),
    ("Catete", 2, "Zona Sul", -22.9270, -43.1790, 25, .003), ("Glória", 2, "Zona Sul", -22.9200, -43.1750, 10, .003),
    ("Humaitá", 2, "Zona Sul", -22.9560, -43.2000, 13, .004), ("Urca", 2, "Zona Sul", -22.9560, -43.1630, 7, .003),
    ("Leme", 2, "Zona Sul", -22.9630, -43.1710, 14, .003), ("Lagoa", 2, "Zona Sul", -22.9710, -43.2100, 20, .004),
    ("Jardim Botânico", 2, "Zona Sul", -22.9660, -43.2230, 17, .005), ("Gávea", 2, "Zona Sul", -22.9780, -43.2330, 19, .005),
    ("São Conrado", 2, "Zona Sul", -22.9990, -43.2700, 14, .005), ("Vidigal", 2, "Zona Sul", -22.9930, -43.2370, 13, .003),
    ("Rocinha", 2, "Zona Sul", -22.9890, -43.2480, 70, .004), ("Cosme Velho", 2, "Zona Sul", -22.9400, -43.1980, 9, .004),
    ("Tijuca", 2, "Grande Tijuca", -22.9320, -43.2400, 163, .008), ("Vila Isabel", 2, "Grande Tijuca", -22.9160, -43.2470, 87, .006),
    ("Grajaú", 2, "Grande Tijuca", -22.9260, -43.2600, 40, .006), ("Andaraí", 2, "Grande Tijuca", -22.9300, -43.2500, 40, .004),
    ("Maracanã", 2, "Grande Tijuca", -22.9120, -43.2300, 26, .004), ("Praça da Bandeira", 2, "Grande Tijuca", -22.9120, -43.2160, 10, .003),
    ("Alto da Boa Vista", 2, "Grande Tijuca", -22.9600, -43.2780, 10, .010), ("Mangueira", 2, "Grande Tijuca", -22.9050, -43.2380, 18, .003),
    # AP3 - Zona Norte
    ("Benfica", 3, "Zona Norte", -22.8890, -43.2310, 24, .004), ("Engenho Novo", 3, "Zona Norte", -22.9050, -43.2670, 46, .005),
    ("Méier", 3, "Zona Norte", -22.9030, -43.2780, 51, .005), ("Todos os Santos", 3, "Zona Norte", -22.8970, -43.2820, 9, .003),
    ("Cachambi", 3, "Zona Norte", -22.8930, -43.2760, 27, .004), ("Engenho de Dentro", 3, "Zona Norte", -22.8920, -43.2970, 46, .005),
    ("Piedade", 3, "Zona Norte", -22.8880, -43.3100, 41, .004), ("Abolição", 3, "Zona Norte", -22.8870, -43.2950, 11, .003),
    ("Pilares", 3, "Zona Norte", -22.8760, -43.3050, 22, .004), ("Lins de Vasconcelos", 3, "Zona Norte", -22.9000, -43.2850, 17, .004),
    ("Sampaio", 3, "Zona Norte", -22.9000, -43.2690, 14, .003), ("Inhaúma", 3, "Zona Norte", -22.8750, -43.2680, 24, .004),
    ("Del Castilho", 3, "Zona Norte", -22.8760, -43.2710, 14, .003), ("Jacaré", 3, "Zona Norte", -22.8870, -43.2600, 8, .003),
    ("Manguinhos", 3, "Zona Norte", -22.8780, -43.2420, 36, .004), ("Bonsucesso", 3, "Zona Norte", -22.8660, -43.2560, 19, .004),
    ("Maré", 3, "Zona Norte", -22.8600, -43.2400, 129, .005), ("Ramos", 3, "Zona Norte", -22.8470, -43.2560, 40, .004),
    ("Olaria", 3, "Zona Norte", -22.8470, -43.2650, 60, .004), ("Penha", 3, "Zona Norte", -22.8420, -43.2800, 78, .006),
    ("Brás de Pina", 3, "Zona Norte", -22.8400, -43.2900, 60, .005), ("Vila da Penha", 3, "Zona Norte", -22.8450, -43.3170, 52, .005),
    ("Vicente de Carvalho", 3, "Zona Norte", -22.8550, -43.3100, 17, .004), ("Irajá", 3, "Zona Norte", -22.8270, -43.3330, 96, .007),
    ("Colégio", 3, "Zona Norte", -22.8420, -43.3300, 25, .004), ("Vigário Geral", 3, "Zona Norte", -22.8100, -43.3150, 36, .004),
    ("Jardim América", 3, "Zona Norte", -22.8190, -43.3250, 24, .004), ("Pavuna", 3, "Zona Norte", -22.8070, -43.3590, 98, .007),
    ("Anchieta", 3, "Zona Norte", -22.8250, -43.4070, 57, .006), ("Guadalupe", 3, "Zona Norte", -22.8420, -43.3830, 47, .005),
    ("Deodoro", 3, "Zona Norte", -22.8530, -43.3830, 12, .005), ("Marechal Hermes", 3, "Zona Norte", -22.8650, -43.3700, 20, .004),
    ("Madureira", 3, "Zona Norte", -22.8730, -43.3380, 52, .005), ("Cascadura", 3, "Zona Norte", -22.8860, -43.3380, 14, .004),
    ("Oswaldo Cruz", 3, "Zona Norte", -22.8720, -43.3460, 40, .004), ("Campinho", 3, "Zona Norte", -22.8800, -43.3450, 13, .003),
    ("Quintino Bocaiúva", 3, "Zona Norte", -22.8900, -43.3170, 24, .004), ("Vila Valqueire", 3, "Zona Norte", -22.8870, -43.3600, 25, .004),
    ("Rocha Miranda", 3, "Zona Norte", -22.8620, -43.3520, 30, .004), ("Costa Barros", 3, "Zona Norte", -22.8250, -43.3700, 28, .004),
    ("Ilha do Governador (Ribeira)", 3, "Ilha do Governador", -22.8190, -43.1770, 20, .004),
    ("Ilha do Governador (Jardim Guanabara)", 3, "Ilha do Governador", -22.8130, -43.2000, 35, .005),
    ("Ilha do Governador (Cocotá)", 3, "Ilha do Governador", -22.8050, -43.1870, 25, .004),
    ("Ilha do Governador (Tauá)", 3, "Ilha do Governador", -22.7900, -43.2010, 25, .004),
    ("Ilha do Governador (Galeão)", 3, "Ilha do Governador", -22.8100, -43.2480, 20, .005),
    # AP4 - Barra / Jacarepaguá
    ("Barra da Tijuca", 4, "Barra e Jacarepaguá", -23.0000, -43.3650, 135, .010), ("Itanhangá", 4, "Barra e Jacarepaguá", -22.9930, -43.3050, 38, .006),
    ("Recreio dos Bandeirantes", 4, "Barra e Jacarepaguá", -23.0180, -43.4640, 91, .010), ("Vargem Grande", 4, "Barra e Jacarepaguá", -23.0150, -43.4890, 17, .008),
    ("Vargem Pequena", 4, "Barra e Jacarepaguá", -22.9950, -43.4500, 21, .008), ("Camorim", 4, "Barra e Jacarepaguá", -22.9780, -43.4000, 6, .006),
    ("Jacarepaguá", 4, "Barra e Jacarepaguá", -22.9340, -43.3640, 160, .010), ("Taquara", 4, "Barra e Jacarepaguá", -22.9230, -43.3790, 54, .005),
    ("Freguesia (Jacarepaguá)", 4, "Barra e Jacarepaguá", -22.9330, -43.3410, 55, .005), ("Pechincha", 4, "Barra e Jacarepaguá", -22.9300, -43.3500, 30, .004),
    ("Tanque", 4, "Barra e Jacarepaguá", -22.9150, -43.3630, 20, .004), ("Curicica", 4, "Barra e Jacarepaguá", -22.9560, -43.3830, 35, .005),
    ("Cidade de Deus", 4, "Barra e Jacarepaguá", -22.9450, -43.3630, 38, .004), ("Praça Seca", 4, "Barra e Jacarepaguá", -22.8930, -43.3490, 60, .005),
    ("Anil", 4, "Barra e Jacarepaguá", -22.9360, -43.3300, 23, .004), ("Gardênia Azul", 4, "Barra e Jacarepaguá", -22.9500, -43.3480, 18, .003),
    # AP5 - Zona Oeste
    ("Bangu", 5, "Zona Oeste", -22.8780, -43.4660, 243, .012), ("Realengo", 5, "Zona Oeste", -22.8780, -43.4290, 180, .010),
    ("Campo dos Afonsos", 5, "Zona Oeste", -22.8750, -43.3940, 8, .005), ("Magalhães Bastos", 5, "Zona Oeste", -22.8650, -43.4200, 25, .004),
    ("Senador Camará", 5, "Zona Oeste", -22.8800, -43.4900, 105, .008), ("Santíssimo", 5, "Zona Oeste", -22.8950, -43.5300, 45, .006),
    ("Campo Grande", 5, "Zona Oeste", -22.9000, -43.5610, 328, .016), ("Cosmos", 5, "Zona Oeste", -22.9100, -43.6000, 70, .008),
    ("Inhoaíba", 5, "Zona Oeste", -22.9180, -43.5900, 60, .008), ("Santa Cruz", 5, "Zona Oeste", -22.9190, -43.6840, 217, .015),
    ("Paciência", 5, "Zona Oeste", -22.9190, -43.6350, 90, .008), ("Sepetiba", 5, "Zona Oeste", -22.9680, -43.7110, 20, .010),
    ("Guaratiba", 5, "Zona Oeste", -23.0680, -43.5900, 128, .020), ("Pedra de Guaratiba", 5, "Zona Oeste", -23.0070, -43.6330, 15, .008),
    ("Barra de Guaratiba", 5, "Zona Oeste", -23.0670, -43.5640, 5, .006), ("Vila Militar", 5, "Zona Oeste", -22.8570, -43.4150, 5, .006),
    ("Gericinó", 5, "Zona Oeste", -22.8570, -43.4800, 2, .008), ("Jardim Sulacap", 5, "Zona Oeste", -22.8830, -43.3900, 10, .004),
]

def norm(s: str) -> str:
    """Normaliza o texto para comparação e devolve o resultado.

    Tira acentos, passa para minúsculas, troca tudo o que não é letra, dígito ou espaço por espaço e
    apara as pontas. Espaços repetidos no meio não são juntados.
    """
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9 ]+", " ", s).strip()


# Apelidos comuns -> nome do bairro em BAIRROS.
_ALIASES = {
    "barra": "Barra da Tijuca", "recreio": "Recreio dos Bandeirantes", "jpa": "Freguesia (Jacarepaguá)",
    "freguesia": "Freguesia (Jacarepaguá)", "ilha": "Ilha do Governador (Jardim Guanabara)",
    "ilha do governador": "Ilha do Governador (Jardim Guanabara)", "cocota": "Ilha do Governador (Cocotá)",
    "ribeira": "Ilha do Governador (Ribeira)", "taua": "Ilha do Governador (Tauá)", "galeao": "Ilha do Governador (Galeão)",
    "jardim guanabara": "Ilha do Governador (Jardim Guanabara)", "quintino": "Quintino Bocaiúva",
    "botanico": "Jardim Botânico", "jd botanico": "Jardim Botânico", "meier": "Méier", "lagoa": "Lagoa",
    "cdd": "Cidade de Deus", "campo grande": "Campo Grande", "bangu": "Bangu", "centro do rio": "Centro",
}
# Nome normalizado (sem acento, minúsculo) -> tupla do bairro, com os apelidos, para geocodificação textual.
_IDX = {norm(b[0]): b for b in BAIRROS}
for a, alvo in _ALIASES.items():
    _IDX[norm(a)] = next(b for b in BAIRROS if b[0] == alvo)


def achar_bairro_texto(texto: str):
    """Procura nome ou apelido de bairro no texto livre e devolve a tupla do bairro, ou None.

    Compara palavras inteiras no texto normalizado, do nome mais longo para o mais curto, e devolve
    o primeiro que aparecer (tupla no formato de BAIRROS).
    """
    t = " " + norm(texto) + " "
    for nome in sorted(_IDX, key=len, reverse=True):
        if f" {nome} " in t:
            return _IDX[nome]
    return None


def bairro_mais_proximo(lat: float, lon: float):
    """Acha o bairro cujo centroide está mais perto do ponto.

    Args:
        lat: Latitude em graus.
        lon: Longitude em graus.

    Returns:
        Tupla (bairro no formato de BAIRROS, distância aproximada em km até o centroide).
    """
    def d(b):
        """Devolve a distância aproximada em km do ponto ao centroide do bairro b."""
        dx = (b[4] - lon) * math.cos(math.radians(lat)) * 111.32
        dy = (b[3] - lat) * 110.57
        return math.hypot(dx, dy)
    b = min(BAIRROS, key=d)
    return b, d(b)


# Caixa aproximada do município do Rio (para validar localização do WhatsApp):
# (lat mínima, lat máxima, lon mínima, lon máxima).
BBOX = (-23.09, -22.74, -43.80, -43.09)


def dentro_do_rio(lat: float, lon: float) -> bool:
    """Diz se o ponto cai dentro da caixa retangular BBOX (aproximação do município, não o limite oficial)."""
    return BBOX[0] <= lat <= BBOX[1] and BBOX[2] <= lon <= BBOX[3]


if __name__ == "__main__":
    print(len(BAIRROS), "bairros;", sum(b[5] for b in BAIRROS), "mil hab. (aprox.)")
    print(bairro_mais_proximo(-22.9711, -43.1863)[0][0], achar_bairro_texto("buraco na rua em Campo Grande")[0])
