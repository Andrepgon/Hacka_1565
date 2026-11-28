// Onde está o problema em cada quadro do banco: [x0, y0, x1, y1], de 0 a 1 (fração da largura e da altura).
// É uma ANOTAÇÃO do banco de imagens, feita à mão. O detector de visão de hoje devolve só rótulo e confiança;
// a cena usa esta anotação para desenhar a caixa quando o detector diz que viu aquele rótulo no quadro.
// Quem lê: nascimento/index.html e na-rua/index.html. A chave é o nome do arquivo .jpg desta pasta.
window.CAIXAS = {
  "buraco_01.jpg": { "rotulo": "buraco", "caixa": [0.455, 0.575, 0.615, 0.690] },
  "buraco_02.jpg": { "rotulo": "buraco", "caixa": [0.420, 0.580, 0.600, 0.670] },
  "tampao_bueiro_01.jpg": { "rotulo": "tampao_bueiro", "caixa": [0.455, 0.615, 0.570, 0.705] },
  "obra_concessionaria_01.jpg": { "rotulo": "obra_concessionaria_mal_fechada", "caixa": [0.440, 0.410, 0.680, 0.560] },
  "lixo_na_via_01.jpg": { "rotulo": "lixo_na_via", "caixa": [0.625, 0.480, 0.780, 0.700] },
  "entulho_01.jpg": { "rotulo": "entulho", "caixa": [0.530, 0.420, 0.760, 0.640] },
  "alagamento_01.jpg": { "rotulo": "alagamento", "caixa": [0.060, 0.340, 0.900, 0.930] },
  "arvore_caida_01.jpg": { "rotulo": "arvore_caida", "caixa": [0.280, 0.150, 0.750, 0.530] },
  "fio_caido_01.jpg": { "rotulo": "fio_caido", "caixa": [0.480, 0.050, 0.790, 0.610] },
  "semaforo_apagado_01.jpg": { "rotulo": "semaforo_apagado", "caixa": [0.465, 0.085, 0.545, 0.195] },
  "lombada_01.jpg": { "rotulo": "lombada", "caixa": [0.320, 0.480, 0.670, 0.555] },
  "buraco_03.jpg": { "rotulo": "buraco", "caixa": [0.410, 0.560, 0.630, 0.670] },
  "buraco_04.jpg": { "rotulo": "buraco", "caixa": [0.615, 0.635, 0.800, 0.790] },
  "tampao_bueiro_02.jpg": { "rotulo": "tampao_bueiro", "caixa": [0.465, 0.595, 0.575, 0.665] },
  "obra_concessionaria_02.jpg": { "rotulo": "obra_concessionaria_mal_fechada", "caixa": [0.360, 0.590, 0.690, 0.665] },
  "lixo_na_via_02.jpg": { "rotulo": "lixo_na_via", "caixa": [0.485, 0.440, 0.780, 0.800] },
  "entulho_02.jpg": { "rotulo": "entulho", "caixa": [0.520, 0.440, 0.780, 0.640] },
  "alagamento_02.jpg": { "rotulo": "alagamento", "caixa": [0.200, 0.440, 0.900, 0.920] },
  "arvore_caida_02.jpg": { "rotulo": "arvore_caida", "caixa": [0.410, 0.290, 0.880, 0.640] },
  "fio_caido_02.jpg": { "rotulo": "fio_caido", "caixa": [0.300, 0.020, 0.800, 0.300] },
  "semaforo_apagado_02.jpg": { "rotulo": "semaforo_apagado", "caixa": [0.665, 0.140, 0.705, 0.240] },
  "lombada_02.jpg": { "rotulo": "lombada", "caixa": [0.360, 0.475, 0.645, 0.530] }
};
