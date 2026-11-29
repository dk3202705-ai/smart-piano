import { useState } from 'react'
import { PlayerProvider } from '@/hooks/PlayerContext'
import { StudioProvider } from '@/hooks/StudioContext'
import { ToastProvider } from '@/hooks/useToast'
import { useRoute } from '@/hooks/useRoute'
import { useComputerKeyboard } from '@/hooks/usePianoKeyboardInput'
import { Sidebar } from '@/components/layout/Sidebar'
import { Header } from '@/components/layout/Header'
import { TransportBar } from '@/components/player/TransportBar'
import { PianoKeyboard } from '@/components/piano/PianoKeyboard'
import { HomePage } from '@/pages/HomePage'
import { StudioPage } from '@/pages/StudioPage'
import { MyMusicPage } from '@/pages/MyMusicPage'
import { MidiLibraryPage } from '@/pages/MidiLibraryPage'
import { SettingsPage } from '@/pages/SettingsPage'

function Shell() {
  const [route, go] = useRoute()
  const [menu, setMenu] = useState(false)
  useComputerKeyboard()
  return (
    <div className="flex h-full">
      <Sidebar route={route} onNavigate={go} open={menu} onClose={() => setMenu(false)} />
      <div className="flex min-w-0 flex-1 flex-col">
        <Header route={route} onMenu={() => setMenu(true)} />
        <main className="scroll-thin flex min-h-0 flex-1 flex-col overflow-y-auto p-4 sm:p-6">
          {route === 'home' && <HomePage go={go} />}
          {route === 'upload' && <StudioPage />}
          {route === 'my-music' && <MyMusicPage go={go} />}
          {route === 'midi' && <MidiLibraryPage go={go} />}
          {route === 'settings' && <SettingsPage />}
        </main>
        <footer className="space-y-3 border-t border-white/[0.07] bg-navy-950/70 px-3 pt-3 backdrop-blur-xl sm:px-6" style={{ paddingBottom: 'calc(0.75rem + var(--safe-bottom))' }}>
          <TransportBar />
          <PianoKeyboard />
        </footer>
      </div>
    </div>
  )
}

export default function App() {
  return (
    <ToastProvider>
      <PlayerProvider>
        <StudioProvider>
          <Shell />
        </StudioProvider>
      </PlayerProvider>
    </ToastProvider>
  )
}
