(() => {
  const mapElement = document.querySelector('[data-route-map], #trip-map')
  if (!mapElement || !window.L) return

  const cameroonCenter = [5.2, 12.2]
  const tripUrl = document.body.dataset.tripUrl || ''
  const cookieToken = () => {
    const value = document.cookie.split('; ').find((part) => part.startsWith('carpool_access='))?.split('=').slice(1).join('=')
    return value ? decodeURIComponent(value) : ''
  }
  const token = () => window.CarPool?.getToken?.() || cookieToken() || localStorage.getItem('carpool_access_token') || ''
  const api = async (url, options = {}) => {
    const headers = new Headers(options.headers || {})
    if (token()) headers.set('Authorization', `Bearer ${token()}`)
    if (options.body && typeof options.body === 'string') headers.set('Content-Type', 'application/json')
    headers.set('Accept', 'application/json')
    const response = await fetch(url, { ...options, headers })
    let data = {}
    try { data = await response.json() } catch { /* empty response */ }
    if (!response.ok) {
      const error = new Error(data.detail || 'Service cartographique indisponible.')
      error.status = response.status
      throw error
    }
    return data
  }

  const map = L.map(mapElement, { scrollWheelZoom: true }).setView(cameroonCenter, 6)
  window.addEventListener('carpool:map-visible', () => {
    map.invalidateSize({ pan: false })
    // Le tableau conducteur sélectionne un trajet après le chargement initial de la carte.
    const selectedTripId = tripIdInput?.value.trim()
    if (selectedTripId && selectedTripId !== currentTripId) {
      currentTripId = selectedTripId
      routeResolved = false
      focusedLivePosition = false
      showLivePosition()
      if (!livePositionTimer) livePositionTimer = window.setInterval(showLivePosition, 10000)
    }
  })
  L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
    maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>',
  }).addTo(map)

  const status = document.querySelector('#map-status, #tracking-status')
  const routeSummary = document.querySelector('#route-summary')
  const routeForm = document.querySelector('#route-form')
  const routeButton = document.querySelector('#route-submit')
  const gpsButton = document.querySelector('#gps-toggle')
  const shareButton = document.querySelector('#share-toggle')
  const followButton = document.querySelector('#follow-toggle')
  const tripIdInput = document.querySelector('#tracking-trip-id')
  const accessTokenInput = document.querySelector('#tracking-token')
  let routeLayer = null
  let shortestRouteLayer = null
  let routeAlternatives = []
  let routePromise = null
  let originMarker = null
  let destinationMarker = null
  let gpsMarker = null
  let gpsAccuracy = null
  let watchId = null
  let sharingWatchId = null
  let lastLocationPushAt = 0
  let followTimer = null
  let followerMarker = null
  let currentTripId = mapElement.dataset.tripId || ''
  const setStatus = (message) => { if (status) status.textContent = message }
  const trackingCredentials = () => ({ tripId: tripIdInput?.value.trim() || currentTripId, token: accessTokenInput?.value.trim() || token() })
  const trackingHeaders = (jwt) => ({ Authorization: `Bearer ${jwt}`, Accept: 'application/json' })

  const hasCoordinates = (key) => mapElement.dataset[key] !== undefined && mapElement.dataset[key] !== '' && Number.isFinite(Number(mapElement.dataset[key]))
  const routeSummaryText = (fastest, shortest) => {
    const fastestText = `Vert : plus rapide, ${Math.max(1, Math.round(fastest.duration / 60))} min · ${(fastest.distance / 1000).toLocaleString('fr-FR', { maximumFractionDigits: 1 })} km`
    return shortest && shortest !== fastest
      ? `${fastestText} · pointillé bleu : plus court proposé, ${(shortest.distance / 1000).toLocaleString('fr-FR', { maximumFractionDigits: 1 })} km`
      : `${fastestText} · aucune alternative plus courte proposée`
  }
  const drawRoute = async (originLat, originLon, destinationLat, destinationLon) => {
    routeLayer?.remove()
    shortestRouteLayer?.remove()
    originMarker?.remove()
    destinationMarker?.remove()
    const origin = [originLat, originLon]
    const destination = [destinationLat, destinationLon]
    originMarker = L.circleMarker(origin, { radius: 6, color: '#08734f', weight: 3, fillColor: 'white', fillOpacity: 1 }).addTo(map).bindPopup('Départ')
    destinationMarker = L.circleMarker(destination, { radius: 6, color: '#08734f', weight: 3, fillColor: '#08734f', fillOpacity: 1 }).addTo(map).bindPopup('Destination')
    map.fitBounds([origin, destination], { padding: [24, 24] })
    const directionsBase = tripUrl || window.location.origin
    routePromise = api(`${directionsBase}/api/v1/directions/`, {
      method: 'POST',
      body: JSON.stringify({ origin_latitude: originLat, origin_longitude: originLon, destination_latitude: destinationLat, destination_longitude: destinationLon }),
    }).then((payload) => {
      routeAlternatives = (payload.routes || []).filter((route) => route.geometry && Number.isFinite(route.distance) && Number.isFinite(route.duration))
      if (!routeAlternatives.length) throw new Error('Aucun itinéraire routier trouvé.')
      const fastest = routeAlternatives.reduce((best, route) => route.duration < best.duration ? route : best)
      const shortest = routeAlternatives.reduce((best, route) => route.distance < best.distance ? route : best)
      if (shortest !== fastest) {
        shortestRouteLayer = L.geoJSON(shortest.geometry, { style: { color: '#2563eb', weight: 5, opacity: 0.72, dashArray: '9 8' } }).addTo(map)
      }
      routeLayer = L.geoJSON(fastest.geometry, { style: { color: '#08734f', weight: 6, opacity: 0.92 } }).addTo(map)
      if (!mapElement.dataset.currentLat) map.fitBounds(routeLayer.getBounds(), { padding: [24, 24] })
      const note = document.querySelector('#route-map-note')
      if (note) note.textContent = `${routeSummaryText(fastest, shortest)} · OpenStreetMap / OSRM`
      return { fastest, shortest, alternatives: routeAlternatives }
    }).catch((error) => {
      const note = document.querySelector('#route-map-note')
      if (note) note.textContent = error.message
      return null
    })
  }

  // Au démarrage, on met en évidence le trajet le plus rapide et on conserve
  // en pointillé bleu le trajet le plus court parmi les options OSRM proposées.
  window.CarPoolMap = window.CarPoolMap || {}
  window.CarPoolMap.showBestTripRoute = async () => {
    const result = routePromise ? await routePromise : null
    if (!result) throw new Error('Impossible de calculer un itinéraire routier entre ces deux points.')
    routeLayer?.remove()
    shortestRouteLayer?.remove()
    shortestRouteLayer = null
    if (result.shortest !== result.fastest) {
      shortestRouteLayer = L.geoJSON(result.shortest.geometry, { style: { color: '#2563eb', weight: 6, opacity: 0.8, dashArray: '9 8' } }).addTo(map)
    }
    routeLayer = L.geoJSON(result.fastest.geometry, { style: { color: '#08734f', weight: 7, opacity: 0.96 } }).addTo(map)
    window.dispatchEvent(new Event('carpool:map-visible'))
    map.fitBounds(routeLayer.getBounds(), { padding: [36, 36] })
    mapElement.scrollIntoView({ behavior: 'smooth', block: 'center' })
    const note = document.querySelector('#route-map-note')
    if (note) note.textContent = `${routeSummaryText(result.fastest, result.shortest)} · itinéraires routiers calculés par OSRM`
    return result
  }
  if (hasCoordinates('originLat') && hasCoordinates('originLon') && hasCoordinates('destinationLat') && hasCoordinates('destinationLon')) {
    void drawRoute(Number(mapElement.dataset.originLat), Number(mapElement.dataset.originLon), Number(mapElement.dataset.destinationLat), Number(mapElement.dataset.destinationLon))
  } else if (mapElement.dataset.originName && mapElement.dataset.destinationName) {
    const note = document.querySelector('#route-map-note')
    const lookup = async (name) => {
      const query = `${name}, Cameroun`
      const result = await api(`${tripUrl}/api/v1/geocode/?q=${encodeURIComponent(query)}`)
      const place = result.results?.[0]
      if (!place) throw new Error(`Lieu introuvable dans OpenStreetMap : ${name}.`)
      return [Number(place.lat), Number(place.lon)]
    }
    ;(async () => {
      try {
        const origin = await lookup(mapElement.dataset.originName)
        await new Promise((resolve) => window.setTimeout(resolve, 1100))
        const destination = await lookup(mapElement.dataset.destinationName)
        await drawRoute(origin[0], origin[1], destination[0], destination[1])
      } catch (error) {
        if (note) note.textContent = `${error.message} Carte indisponible pour ce trajet.`
      }
    })()
  }

  if (mapElement.dataset.currentLat && mapElement.dataset.currentLon) {
    const currentPoint = [Number(mapElement.dataset.currentLat), Number(mapElement.dataset.currentLon)]
    gpsMarker = L.circleMarker(currentPoint, { radius: 9, color: '#08734f', weight: 3, fillColor: 'white', fillOpacity: 1 }).addTo(map).bindPopup('Position du véhicule')
  }

  const reservationId = mapElement.dataset.reservationId || ''
  const bookingUrl = document.body.dataset.bookingUrl || ''
  const routeMapNote = document.querySelector('#route-map-note')
  let livePositionTimer = null
  let routeResolved = false
  let focusedLivePosition = false
  let livePositionRequest = false
  async function showLivePosition() {
    if (livePositionRequest) return
    livePositionRequest = true
    let liveData = null
    let gpsUnavailable = false
    try {
      if (!token()) {
        if (routeMapNote && reservationId) routeMapNote.textContent = 'Connectez-vous pour charger les informations de ce trajet.'
        return
      }
      if (!currentTripId && reservationId && bookingUrl) {
        const reservation = await api(`${bookingUrl}/api/v1/reservations/${encodeURIComponent(reservationId)}/`)
        currentTripId = reservation.trip_id
      }
      if (!currentTripId) return
      try {
        // La position live est prioritaire : elle ne doit pas attendre OSM/OSRM.
        liveData = await api(`${tripUrl}/api/v1/trips/${encodeURIComponent(currentTripId)}/gps/location/`, { cache: 'no-store' })
      } catch (error) {
        gpsUnavailable = error.status === 404
        if (error.status !== 404 && routeMapNote) routeMapNote.textContent = error.message
      }

      if (liveData) {
        const point = [Number(liveData.latitude), Number(liveData.longitude)]
        gpsMarker = gpsMarker ? gpsMarker.setLatLng(point) : L.circleMarker(point, { radius: 9, color: '#08734f', weight: 3, fillColor: 'white', fillOpacity: 1 }).addTo(map).bindPopup('Position du conducteur')
        if (!focusedLivePosition) { map.setView(point, 14); focusedLivePosition = true }
      }

      // L’itinéraire est facultatif pour afficher le point GPS du conducteur.
      if (!routeResolved) {
        routeResolved = true
        try {
          const trip = await api(`${tripUrl}/api/v1/trips/${encodeURIComponent(currentTripId)}/`)
          mapElement.dataset.originName = trip.origin_meeting_point || trip.origin.name
          mapElement.dataset.destinationName = trip.destination_meeting_point || trip.destination.name
          if (trip.origin_latitude != null && trip.origin_longitude != null
              && trip.destination_latitude != null && trip.destination_longitude != null) {
            await drawRoute(Number(trip.origin_latitude), Number(trip.origin_longitude), Number(trip.destination_latitude), Number(trip.destination_longitude))
          } else {
            const geocode = async (name) => {
              const result = await api(`${tripUrl}/api/v1/geocode/?q=${encodeURIComponent(`${name}, Cameroun`)}`)
              if (!result.results?.length) throw new Error(`Lieu introuvable dans OpenStreetMap : ${name}.`)
              return result.results[0]
            }
            const origin = await geocode(trip.origin.name)
            await new Promise((resolve) => window.setTimeout(resolve, 1100))
            const destination = await geocode(trip.destination.name)
            await drawRoute(Number(origin.lat), Number(origin.lon), Number(destination.lat), Number(destination.lon))
          }
        } catch (error) {
          if (!liveData && routeMapNote) routeMapNote.textContent = error.message
        }
      }

      if (liveData && routeMapNote) {
        const point = [Number(liveData.latitude), Number(liveData.longitude)]
        map.setView(point, Math.max(map.getZoom(), 14))
        const updated = new Date(liveData.updated_at).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit', second: '2-digit' })
        routeMapNote.textContent = `Position du conducteur actualisée à ${updated} · visible aux passagers inscrits`
      } else if (gpsUnavailable && routeMapNote) {
        routeMapNote.textContent = 'En attente du partage GPS et de la première position du conducteur…'
      }
    } catch (error) {
      if (routeMapNote && !routeMapNote.dataset.initialText) routeMapNote.dataset.initialText = routeMapNote.textContent
      if (routeMapNote && error.message) routeMapNote.textContent = error.message
    } finally {
      livePositionRequest = false
    }
  }
  if (!reservationId && !currentTripId && routeMapNote) routeMapNote.textContent = 'Aucune réservation sélectionnée.'
  if (reservationId || currentTripId) {
    showLivePosition()
    livePositionTimer = window.setInterval(showLivePosition, 5000)
  }

  if (routeForm && routeButton) routeForm.addEventListener('submit', async (event) => {
    event.preventDefault()
    routeButton.disabled = true
    routeSummary?.classList.add('hidden')
    if (routeLayer) map.removeLayer(routeLayer)
    setStatus('Recherche des lieux puis calcul de l’itinéraire…')
    try {
      const originQuery = document.querySelector('#origin-query').value.trim()
      const destinationQuery = document.querySelector('#destination-query').value.trim()
      const search = async (query) => {
        const data = await api(`${tripUrl}/api/v1/geocode/?q=${encodeURIComponent(query)}`)
        if (!data.results?.length) throw new Error(`Aucun lieu trouvé pour « ${query} ».`)
        return data.results[0]
      }
      const start = await search(originQuery)
      await new Promise((resolve) => window.setTimeout(resolve, 1000))
      const end = await search(destinationQuery)
      const routeData = await api(`${tripUrl}/api/v1/directions/`, { method: 'POST', body: JSON.stringify({
        origin_longitude: Number(start.lon), origin_latitude: Number(start.lat), destination_longitude: Number(end.lon), destination_latitude: Number(end.lat),
      }) })
      const bestRoute = routeData.routes?.[0]
      if (!bestRoute) throw new Error('Aucun itinéraire routier trouvé entre ces lieux.')
      originMarker?.remove(); destinationMarker?.remove()
      originMarker = L.marker([Number(start.lat), Number(start.lon)]).addTo(map).bindPopup('Départ')
      destinationMarker = L.marker([Number(end.lat), Number(end.lon)]).addTo(map).bindPopup('Destination')
      routeLayer = L.geoJSON(bestRoute.geometry, { style: { color: '#08734f', weight: 6, opacity: 0.9 } }).addTo(map)
      map.fitBounds(routeLayer.getBounds(), { padding: [36, 36] })
      if (routeSummary) {
        routeSummary.textContent = `${Math.max(1, Math.round(bestRoute.duration / 60))} min · ${(bestRoute.distance / 1000).toLocaleString('fr-FR', { maximumFractionDigits: 1 })} km · voiture`
        routeSummary.classList.remove('hidden')
      }
      setStatus('Itinéraire prêt. Les temps sont estimés et ne reflètent pas le trafic en direct.')
    } catch (error) { setStatus(error instanceof Error ? error.message : 'Service cartographique indisponible.') }
    finally { routeButton.disabled = false }
  })

  if (gpsButton) gpsButton.addEventListener('click', () => {
    if (watchId !== null) {
      navigator.geolocation.clearWatch(watchId); watchId = null
      gpsButton.textContent = 'Utiliser ma position GPS'; setStatus('Suivi GPS arrêté.'); return
    }
    if (!navigator.geolocation) { setStatus('La géolocalisation n’est pas disponible sur cet appareil.'); return }
    gpsButton.disabled = true; setStatus('Demande d’autorisation de localisation…')
    watchId = navigator.geolocation.watchPosition(({ coords }) => {
      const point = [coords.latitude, coords.longitude]
      gpsMarker = gpsMarker ? gpsMarker.setLatLng(point) : L.marker(point).addTo(map).bindPopup('Votre position')
      gpsAccuracy = gpsAccuracy ? gpsAccuracy.setLatLng(point).setRadius(coords.accuracy) : L.circle(point, { radius: coords.accuracy, color: '#08734f', fillOpacity: 0.08 }).addTo(map)
      map.panTo(point); gpsButton.disabled = false; gpsButton.textContent = 'Arrêter le suivi GPS'
      setStatus(`Position mise à jour · précision environ ${Math.round(coords.accuracy)} m.`)
    }, (error) => { watchId = null; gpsButton.disabled = false; setStatus(error.code === 1 ? 'Autorisez la localisation dans votre navigateur.' : 'Position GPS indisponible.') }, { enableHighAccuracy: true, maximumAge: 5000, timeout: 15000 })
  })

  async function setGpsSharing(enabled) {
    const { tripId, token: jwt } = trackingCredentials()
    if (!tripId || !jwt) throw new Error('Connectez-vous puis ouvrez un trajet confirmé pour partager votre position.')
    await api(`${tripUrl}/api/v1/trips/${encodeURIComponent(tripId)}/gps/sharing/`, { method: 'POST', headers: trackingHeaders(jwt), body: JSON.stringify({ enabled }) })
  }

  if (shareButton) shareButton.addEventListener('click', async () => {
    if (sharingWatchId !== null) {
      navigator.geolocation.clearWatch(sharingWatchId); sharingWatchId = null
      try { await setGpsSharing(false); shareButton.textContent = 'Partager ma position sur ce trajet'; setStatus('Partage GPS arrêté et dernière position supprimée.') }
      catch (error) { setStatus(error.message) }
      return
    }
    if (!navigator.geolocation) { setStatus('La géolocalisation n’est pas disponible sur cet appareil.'); return }
    shareButton.disabled = true
    try {
      await setGpsSharing(true)
      sharingWatchId = navigator.geolocation.watchPosition(async ({ coords }) => {
        const point = [coords.latitude, coords.longitude]
        gpsMarker = gpsMarker ? gpsMarker.setLatLng(point) : L.marker(point).addTo(map).bindPopup('Votre position partagée')
        gpsAccuracy = gpsAccuracy ? gpsAccuracy.setLatLng(point).setRadius(coords.accuracy) : L.circle(point, { radius: coords.accuracy, color: '#08734f', fillOpacity: 0.08 }).addTo(map)
        map.panTo(point)
        if (Date.now() - lastLocationPushAt < 5000) return
        lastLocationPushAt = Date.now()
        const { tripId, token: jwt } = trackingCredentials()
        try {
          await api(`${tripUrl}/api/v1/trips/${encodeURIComponent(tripId)}/gps/location/`, { method: 'POST', headers: trackingHeaders(jwt), body: JSON.stringify({ latitude: coords.latitude, longitude: coords.longitude, accuracy_m: Math.round(coords.accuracy) }) })
          setStatus(`Position partagée · précision environ ${Math.round(coords.accuracy)} m.`)
        } catch (error) { setStatus(error.message) }
      }, (error) => {
        if (sharingWatchId !== null) navigator.geolocation.clearWatch(sharingWatchId)
        sharingWatchId = null; shareButton.textContent = 'Partager ma position sur ce trajet'
        void setGpsSharing(false).catch(() => {})
        setStatus(error.code === 1 ? 'Autorisez la localisation pour partager votre position.' : 'Position GPS indisponible.')
      }, { enableHighAccuracy: true, maximumAge: 5000, timeout: 15000 })
      shareButton.textContent = 'Arrêter et désactiver le partage'; setStatus('Partage activé. En attente du GPS…')
    } catch (error) { setStatus(error.message) }
    finally { shareButton.disabled = false }
  })

  async function refreshSharedPosition() {
    const { tripId, token: jwt } = trackingCredentials()
    if (!tripId || !jwt) throw new Error('Connectez-vous pour suivre la position partagée.')
    const data = await api(`${tripUrl}/api/v1/trips/${encodeURIComponent(tripId)}/gps/location/`, { headers: trackingHeaders(jwt), cache: 'no-store' })
    const point = [Number(data.latitude), Number(data.longitude)]
    followerMarker = followerMarker ? followerMarker.setLatLng(point) : L.marker(point).addTo(map).bindPopup('Position du conducteur')
    if (followTimer === 'first') map.setView(point, 15)
    setStatus(`Position reçue · précision ${Math.round(data.accuracy_m)} m · ${new Date(data.updated_at).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' })}.`)
  }

  if (followButton) followButton.addEventListener('click', async () => {
    if (followTimer !== null) {
      if (typeof followTimer === 'number') window.clearInterval(followTimer)
      followTimer = null; followerMarker?.remove(); followerMarker = null
      followButton.textContent = 'Suivre la position partagée'; setStatus('Suivi arrêté.'); return
    }
    try {
      followTimer = 'first'; await refreshSharedPosition()
      followTimer = window.setInterval(() => refreshSharedPosition().catch((error) => setStatus(error.message)), 10000)
      followButton.textContent = 'Arrêter le suivi du trajet'
    } catch (error) { followTimer = null; setStatus(error.message) }
  })

  window.addEventListener('pagehide', () => {
    if (watchId !== null) navigator.geolocation.clearWatch(watchId)
    if (sharingWatchId !== null) {
      navigator.geolocation.clearWatch(sharingWatchId)
      const { tripId, token: jwt } = trackingCredentials()
      if (tripId && jwt) fetch(`${tripUrl}/api/v1/trips/${encodeURIComponent(tripId)}/gps/sharing/`, { method: 'POST', headers: { ...trackingHeaders(jwt), 'Content-Type': 'application/json' }, body: JSON.stringify({ enabled: false }), keepalive: true }).catch(() => {})
    }
    if (typeof followTimer === 'number') window.clearInterval(followTimer)
    if (livePositionTimer !== null) window.clearInterval(livePositionTimer)
  }, { once: true })
})()
