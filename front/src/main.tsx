// Ponto de entrada do chat React do template: define o título da aba e monta <Chat /> em #root.
// Não é tela do produto. O backend serve o build (front/dist) pela rota coringa de mount_front
// (backend/app/main.py), que responde a qualquer caminho que nenhuma outra rota atende.
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { Chat } from './components/Chat'
import { APP_NAME } from './config'
import './index.css'

document.title = APP_NAME

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <Chat />
  </StrictMode>,
)
