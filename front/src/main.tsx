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
