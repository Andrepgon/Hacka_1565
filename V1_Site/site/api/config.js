// Função do Vercel: faz o papel da rota /api/config do servir.py.
// Entrega ao navegador a chave pública do mapa (MapTiler), lida da variável MAPTILER_API_KEY do projeto.
// A chave aparece no navegador de qualquer jeito: restrinja o domínio dela no painel da MapTiler.
/**
 * GET /api/config: devolve { maptiler_api_key } (texto vazio sem a variável), sem cache.
 * Responde igual a qualquer método.
 */
module.exports = (req, res) => {
  res.setHeader('Cache-Control', 'no-store');
  res.status(200).json({ maptiler_api_key: process.env.MAPTILER_API_KEY || '' });
};
