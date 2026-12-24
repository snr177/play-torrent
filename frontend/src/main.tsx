import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import App from './App'
import '@fontsource/chewy'
import '@fontsource-variable/baloo-2'
import '@fontsource-variable/nunito'
import './styles.css'
import './theme.css'
import { installEffects } from './fx'

installEffects()

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
