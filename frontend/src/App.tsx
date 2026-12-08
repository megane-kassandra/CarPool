import { useEffect, useRef, useState } from 'react'
import mapboxgl from 'mapbox-gl'
import { SearchBox } from '@mapbox/search-js-react'

import 'mapbox-gl/dist/mapbox-gl.css'
import './App.css'

const accessToken = import.meta.env.VITE_MAPBOX_ACCESS_TOKEN as string | undefined
// Yaoundé, Cameroun. Mapbox and GeoJSON expect [longitude, latitude].
const yaounde: [number, number] = [11.5021, 3.8480]

function App() {
  const mapRef = useRef<mapboxgl.Map | null>(null)
  const mapContainerRef = useRef<HTMLDivElement>(null)
  const [mapReady, setMapReady] = useState(false)
  const [inputValue, setInputValue] = useState('')
  const [locationError, setLocationError] = useState('')

  useEffect(() => {
    if (!accessToken || !mapContainerRef.current) return

    const map = new mapboxgl.Map({
      accessToken,
      style: 'mapbox://styles/mapbox/streets-v12',
      container: mapContainerRef.current,
      center: yaounde,
      zoom: 12,
    })
    mapRef.current = map
    map.addControl(new mapboxgl.NavigationControl({ showCompass: false }), 'bottom-right')
    map.on('load', () => setMapReady(true))

    return () => {
      map.remove()
      mapRef.current = null
    }
  }, [])

  const locateMe = () => {
    setLocationError('')
    if (!navigator.geolocation) {
      setLocationError('La géolocalisation n’est pas disponible sur cet appareil.')
      return
    }
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        mapRef.current?.flyTo({ center: [coords.longitude, coords.latitude], zoom: 15 })
      },
      () => setLocationError('Position indisponible. Autorisez la géolocalisation ou recherchez un lieu.'),
      { enableHighAccuracy: true, timeout: 10000 },
    )
  }

  return (
    <main className="app-shell">
      <div id="map-container" ref={mapContainerRef} aria-label="Carte de Yaoundé" />

      <header className="topbar">
        <a className="brand" href="#accueil" aria-label="CarPool, accueil">
          <span className="brand-mark" aria-hidden="true">C</span>
          <span>carpool<span className="brand-dot">.</span></span>
        </a>
        <div className="city-pill"><span className="city-dot" /> Yaoundé, Cameroun</div>
        <button className="login-button" type="button">Connexion</button>
      </header>

      <section className="search-panel" aria-label="Rechercher un lieu">
        <p className="eyebrow">COVOITURAGE AU CAMEROUN</p>
        <h1>Vos trajets,<br /><span>plus simples.</span></h1>
        <p className="intro">Trouvez votre point de départ ou d’arrivée à Yaoundé.</p>
        <div className="search-wrap">
          {accessToken && mapReady ? (
            <SearchBox
              accessToken={accessToken}
              map={mapRef.current ?? undefined}
              mapboxgl={mapboxgl}
              value={inputValue}
              options={{ country: 'CM', language: 'fr', proximity: yaounde }}
              onChange={setInputValue}
              marker
            />
          ) : (
            <div className="token-message">
              {accessToken ? 'Chargement de la carte…' : 'Ajoutez VITE_MAPBOX_ACCESS_TOKEN dans frontend/.env pour activer la carte.'}
            </div>
          )}
        </div>
        <button className="location-button" type="button" onClick={locateMe}>
          <span aria-hidden="true">◎</span> Utiliser ma position
        </button>
        {locationError && <p className="error-message" role="status">{locationError}</p>}
        <div className="coverage-note"><span aria-hidden="true">✦</span> Yaoundé et ses environs</div>
      </section>

      <div className="map-caption"><span className="map-caption-dot" /> Carte de Yaoundé</div>
      <div className="map-attribution-note">Les positions sont indicatives</div>
    </main>
  )
}

export default App
