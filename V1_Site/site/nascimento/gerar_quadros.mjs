// Gera os quadros da câmera frontal com o Higgsfield (GPT Image 2.5) e salva em quadros/.
// São IMAGENS GERADAS POR IA, não fotos: servem para a demo enquanto não há vídeo real de ônibus.
// Os nomes batem com backend/data/imagens/manifesto.json.
//
//   node gerar_quadros.mjs                 gera só os que faltam
//   node gerar_quadros.mjs buraco_01       gera de novo um quadro específico
//
// Precisa do CLI `higgsfield` logado. O primeiro quadro (normal_01) é a referência de enquadramento
// dos outros: passe o id do job em REF.
// Grava cada quadro como <nome>.png. O site e o gerar_videos.mjs usam <nome>.jpg; este script não
// converte. Sem argumentos, pula os nomes que já têm .png ou .jpg na pasta. Nome fora de QUADROS é
// ignorado. Uma falha imprime FALHA e o script segue com os outros.
import { spawn } from 'node:child_process';
import { existsSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const PASTA = join(dirname(fileURLToPath(import.meta.url)), 'quadros');
const REF = 'b999252c-31a6-4002-9264-62bf525099ff'; // job do normal_01
const ANTES = 'Same bus front windshield dashcam as the reference image: same camera framing with the windshield frame, wipers and dashboard visible, same neighborhood style in the West Zone of Rio de Janeiro, same overcast daylight, but a different block of the street (different houses, walls and poles). ';
const DEPOIS = ' No people, no faces, no readable text or licence plates, no overlays, no watermark. Photorealistic, looks like a real compressed video frame from a transit bus camera.';
const QUADROS = {
  normal_02: 'Ordinary street with nothing wrong with the road: a small shop with a closed metal shutter and no sign, one parked car, a gentle curve ahead.',
  normal_03: 'Ordinary slightly wider street with a bus stop pole far ahead and a strip of grass by the sidewalk. The asphalt is in fair condition, no road problems.',
  lombada_01: 'A speed bump painted with yellow and black diagonal stripes crosses the whole road about 12 meters ahead, clearly visible.',
  buraco_01: 'A large deep pothole in the asphalt of the bus lane about 10 meters ahead, roughly 80 cm wide, with broken jagged edges, exposed gravel base and loose stones around it. The rest of the road is fine.',
  buraco_02: 'Two medium potholes close together in the bus lane about 8 meters ahead, one with a little muddy water at the bottom, with cracked alligator asphalt around them.',
  tampao_bueiro_01: 'A sunken round cast-iron manhole cover in the bus lane about 8 meters ahead, sitting several centimeters below the asphalt, with a broken ring of asphalt around it.',
  obra_concessionaria_01: 'A badly closed utility trench about 10 meters ahead: a rectangular cut across half of the lane filled with loose dirt and gravel, uneven and sunken, with one orange traffic cone left beside it.',
  lixo_na_via_01: 'A pile of black garbage bags and loose trash spilling from the curb onto the right side of the roadway about 10 meters ahead.',
  entulho_01: 'A heap of construction rubble (broken bricks, concrete chunks, roof tiles) dumped on the right side of the roadway about 10 meters ahead, taking part of the lane.',
  alagamento_01: 'The street ahead is flooded: brown standing water covers the whole roadway starting 10 meters ahead for a long stretch, reflecting the grey sky, with the curbs under water and a few rain drops on the windshield.',
  arvore_caida_01: 'A large tree has fallen across the road about 15 meters ahead, with the trunk and leafy branches blocking most of both lanes.',
  fio_caido_01: 'A loose black utility cable has fallen from a pole and hangs low across the road about 10 meters ahead, sagging down until it touches the asphalt on the right lane.',
  semaforo_apagado_01: 'An intersection about 20 meters ahead with a traffic light on a pole with a mast arm over the road. All the lamps of the traffic light are off (dark, unlit). The cross street is visible.',
  // Mais variedade para a tela "Na rua": o simulador sorteia entre os quadros do mesmo rótulo.
  normal_04: 'Ordinary street with nothing wrong with the road: low walls painted in faded colors, a tall utility pole on the right, a motorcycle parked by the curb. The asphalt is fine.',
  normal_05: 'Ordinary avenue with two lanes in each direction and a narrow median with small trees. Light traffic far ahead, no road problems.',
  buraco_03: 'A wide shallow pothole filled with rain water in the middle of the bus lane about 10 meters ahead, with crumbling edges and asphalt pieces scattered around. Wet road after rain.',
  buraco_04: 'A deep pothole right next to the curb on the right side of the bus lane about 8 meters ahead, with a broken edge of the gutter and exposed gravel.',
  tampao_bueiro_02: 'A rectangular storm drain grate in the bus lane about 8 meters ahead that is broken and partly missing, leaving a dark hole in the asphalt.',
  obra_concessionaria_02: 'A patched utility repair about 10 meters ahead: a long strip of darker, lumpy asphalt across the lane, sunken in the middle, with a crack around its edges. No workers.',
  lixo_na_via_02: 'An overturned plastic waste bin and scattered garbage (bags, cardboard boxes, bottles) spread across the right lane about 12 meters ahead.',
  entulho_02: 'A pile of sand, broken concrete blocks and a discarded old sofa dumped on the right side of the road about 10 meters ahead, taking part of the lane.',
  alagamento_02: 'A low point of the street ahead is flooded: a large puddle of brown water covers the right lane and half of the left lane about 12 meters ahead, with the curb and the drain under water.',
  arvore_caida_02: 'A large tree branch has broken off and fallen onto the right lane about 12 meters ahead, with leafy branches spread over the asphalt and touching the sidewalk.',
  fio_caido_02: 'Several loose black telecom cables hang very low from a pole across the road about 12 meters ahead, a tangled bundle sagging almost to the height of the bus windshield.',
  semaforo_apagado_02: 'An intersection about 20 meters ahead with a traffic light mounted on a pole at the right corner. All three lamps are dark and unlit. Cars wait at the cross street.',
  lombada_02: 'A speed bump made of asphalt, with faded white painted stripes, crosses the whole road about 12 meters ahead, with a yellow warning sign on a pole by the curb (no readable text).',
};

/**
 * Gera um quadro pelo CLI do Higgsfield (GPT Image 2.5, 16:9, 1k, com REF como referência) e grava
 * quadros/<nome>.png. O prompt é ANTES + a descrição em QUADROS + DEPOIS.
 * @param {string} nome chave de QUADROS, por exemplo "buraco_01".
 * @returns {Promise<void>} resolve sempre, também quando falha (a falha só é impressa).
 */
function gerar(nome) {
  return new Promise(resolve => {
    // O prompt vai pela entrada padrão: no Windows o shell quebraria o texto nos espaços.
    const p = spawn('higgsfield', ['generate', 'create', 'gpt_image_2_5', '--image', REF,
      '--aspect_ratio', '16:9', '--quality', 'medium', '--resolution', '1k', '--wait', '--wait-timeout', '15m', '--json'], { shell: process.platform === 'win32' });
    p.stdin.end(ANTES + QUADROS[nome] + DEPOIS);
    let out = '', err = '';
    p.stdout.on('data', d => (out += d)); p.stderr.on('data', d => (err += d));
    p.on('close', async () => {
      try {
        const job = JSON.parse(out.slice(out.indexOf('[')))[0];
        if (job.status !== 'completed') throw new Error('status ' + job.status);
        const dados = Buffer.from(await (await fetch(job.result_url)).arrayBuffer());
        writeFileSync(join(PASTA, nome + '.png'), dados);
        console.log('ok   ', nome, job.id);
      } catch (e) { console.log('FALHA', nome, String(e.message).slice(0, 120), err.slice(0, 200)); }
      resolve();
    });
  });
}

const pedidos = process.argv.slice(2).length ? process.argv.slice(2) : Object.keys(QUADROS).filter(n => !existsSync(join(PASTA, n + '.png')) && !existsSync(join(PASTA, n + '.jpg')));
const fila = pedidos.filter(n => QUADROS[n]);
// Cinco gerações em paralelo, tirando nomes da mesma fila.
await Promise.all(Array.from({ length: 5 }, async () => { while (fila.length) await gerar(fila.shift()); }));
