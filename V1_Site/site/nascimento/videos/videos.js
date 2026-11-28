// Clipes da câmera frontal, GERADOS POR IA (Higgsfield, Seedance 2.5) a partir de um quadro de ../quadros/.
// A tela "Na rua" toca o clipe do quadro que o detector marcou na passagem; se aquele quadro não tem clipe,
// toca um do mesmo rótulo. É só ilustração: rótulo, confiança e acelerômetro vêm do backend.
// Caminho do vídeo relativo a esta pasta. Para gerar mais: node ../gerar_videos.mjs <quadro>.
// O clipe de buraco_01 aponta para o vídeo de abertura da cena (../abertura.mp4), que não sai do gerar_videos.mjs.
// Quem lê: na-rua/index.html (clipeDe), que procura primeiro o quadro exato e depois o mesmo rótulo.
window.VIDEOS = [
  { "quadro": "buraco_02.jpg", "rotulo": "buraco", "video": "buraco_02.mp4" },
  { "quadro": "buraco_01.jpg", "rotulo": "buraco", "video": "../abertura.mp4" },
  { "quadro": "tampao_bueiro_01.jpg", "rotulo": "tampao_bueiro", "video": "tampao_bueiro_01.mp4" },
  { "quadro": "obra_concessionaria_01.jpg", "rotulo": "obra_concessionaria_mal_fechada", "video": "obra_concessionaria_01.mp4" },
  { "quadro": "lixo_na_via_01.jpg", "rotulo": "lixo_na_via", "video": "lixo_na_via_01.mp4" },
  { "quadro": "alagamento_01.jpg", "rotulo": "alagamento", "video": "alagamento_01.mp4" },
  { "quadro": "arvore_caida_01.jpg", "rotulo": "arvore_caida", "video": "arvore_caida_01.mp4" },
  { "quadro": "fio_caido_01.jpg", "rotulo": "fio_caido", "video": "fio_caido_01.mp4" },
  { "quadro": "semaforo_apagado_01.jpg", "rotulo": "semaforo_apagado", "video": "semaforo_apagado_01.mp4" }
];
