// Gera os clipes da câmera frontal com o Higgsfield (Seedance 2.5) a partir dos quadros de quadros/, e salva em videos/.
// São VÍDEOS GERADOS POR IA, não gravações: a tela "Na rua" toca o clipe da passagem como ilustração.
// Nenhum dado sai deles: rótulo, confiança e acelerômetro vêm do backend.
//
//   node gerar_videos.mjs                  gera só os que faltam
//   node gerar_videos.mjs alagamento_01    gera de novo um clipe específico
//
// Precisa do CLI `higgsfield` logado. Depois de gerar, acrescente o clipe em videos/videos.js.
// O quadro de partida é quadros/<nome>.jpg e o clipe sai em videos/<nome>.mp4 (5 s, 720p, sem áudio).
// Sem argumentos, pula os nomes que já têm .mp4. Nome fora de CLIPES é ignorado. Uma falha imprime
// FALHA e o script segue com os outros.
import { spawn } from 'node:child_process';
import { existsSync, mkdirSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const AQUI = dirname(fileURLToPath(import.meta.url));
const QUADROS = join(AQUI, 'quadros'), PASTA = join(AQUI, 'videos');
const ANTES = 'First-person view from the front windshield camera of a city bus, continuous shot with no cuts, starting exactly on this frame. ';
const DEPOIS = ' Realistic transit bus dashcam footage, steady camera with natural motion blur and slight vibration, overcast daylight. No people, no faces, no readable text or licence plates, no overlays.';
const CLIPES = {
  buraco_02: 'The bus drives ahead at about 25 km/h and its right wheels go right over the potholes: the camera jolts up and down sharply once, then the bus keeps going down the street.',
  tampao_bueiro_01: 'The bus drives ahead at about 25 km/h and the wheels hit the sunken manhole cover: the camera gives one short hard jolt, then the bus keeps going.',
  obra_concessionaria_01: 'The bus slows down approaching the badly closed trench, rolls over the loose dirt and gravel with the camera bouncing and shaking for a moment, then continues slowly.',
  lixo_na_via_01: 'The bus drives ahead slowly and steers gently to the left to go around the garbage bags on the right side of the road, which pass by on the right and leave the frame.',
  alagamento_01: 'The bus slows down to walking speed and drives into the flooded street, pushing a small wave of brown water to the sides; rain drops on the windshield, wipers swipe once.',
  arvore_caida_01: 'The bus drives ahead slowly and comes to a full stop a few meters before the fallen tree that blocks the road. The camera stays still while leaves move gently in the wind.',
  fio_caido_01: 'The bus slows down and steers gently to the left to avoid the low hanging cable, which passes by close on the right side of the windshield.',
  semaforo_apagado_01: 'The bus drives slowly toward the intersection, slows down under the dark, unlit traffic light, and crosses the intersection carefully. The traffic light stays completely off the whole time.',
};

/**
 * Gera um clipe pelo CLI do Higgsfield (Seedance 2.5) a partir de quadros/<nome>.jpg e grava
 * videos/<nome>.mp4. O prompt é ANTES + a descrição em CLIPES + DEPOIS.
 * @param {string} nome chave de CLIPES, por exemplo "alagamento_01".
 * @returns {Promise<void>} resolve sempre, também quando falha (a falha só é impressa).
 */
function gerar(nome) {
  return new Promise(resolve => {
    // O prompt vai pela entrada padrão: no Windows o shell quebraria o texto nos espaços.
    const p = spawn('higgsfield', ['generate', 'create', 'seedance_2_5', '--mode', 'omni_reference', '--start-image', join(QUADROS, nome + '.jpg'),
      '--duration', '5', '--resolution', '720p', '--aspect_ratio', '16:9', '--generate_audio', 'false',
      '--wait', '--wait-timeout', '25m', '--json'], { shell: process.platform === 'win32' });
    p.stdin.end(ANTES + CLIPES[nome] + DEPOIS);
    let out = '', err = '';
    p.stdout.on('data', d => (out += d)); p.stderr.on('data', d => (err += d));
    p.on('close', async () => {
      try {
        const job = JSON.parse(out.slice(out.indexOf('[')))[0];
        if (job.status !== 'completed') throw new Error('status ' + job.status);
        writeFileSync(join(PASTA, nome + '.mp4'), Buffer.from(await (await fetch(job.result_url)).arrayBuffer()));
        console.log('ok   ', nome, job.id);
      } catch (e) { console.log('FALHA', nome, String(e.message).slice(0, 120), err.slice(0, 300), out.slice(0, 300)); }
      resolve();
    });
  });
}

mkdirSync(PASTA, { recursive: true });
const pedidos = process.argv.slice(2).length ? process.argv.slice(2) : Object.keys(CLIPES).filter(n => !existsSync(join(PASTA, n + '.mp4')));
const fila = pedidos.filter(n => CLIPES[n]);
// Quatro gerações em paralelo, tirando nomes da mesma fila.
await Promise.all(Array.from({ length: 4 }, async () => { while (fila.length) await gerar(fila.shift()); }));
