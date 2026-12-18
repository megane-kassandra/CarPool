(() => {
  const form = document.querySelector('#profile-form')
  if (!form) return
  const photoForm = document.querySelector('#profile-photo-form')
  const status = document.querySelector('#profile-status')
  const cityStatus = document.querySelector('#city-gps-status')
  const cityStart = document.querySelector('#city-gps-start')
  const cityStop = document.querySelector('#city-gps-stop')
  const profileUrl = `${form.dataset.profileApi}/me/`
  const token = () => window.CarPool?.getToken?.() || localStorage.getItem('carpool_access_token') || ''
  let cityWatchId = null
  let lastReverseLookup = 0

  async function loadPrivateImage(url, imageId, emptyId) {
    const response = await fetch(url, { headers: { Authorization: `Bearer ${token()}`, Accept: 'image/*' } })
    if (!response.ok) return
    const image = document.querySelector(imageId)
    image.src = URL.createObjectURL(await response.blob())
    image.classList.remove('hidden')
    document.querySelector(emptyId)?.classList.add('hidden')
  }

  async function loadPhoto() {
    await loadPrivateImage(`${profileUrl}photo/`, '#profile-photo', '#profile-photo-empty')
    await loadPrivateImage(`${profileUrl}identity-document/`, '#profile-document-preview', '#profile-document-empty')
  }

  async function loadProfile() {
    if (!token()) { status.textContent = 'Connectez-vous pour consulter et modifier votre profil.'; return }
    try {
      const data = await window.CarPool.api(profileUrl)
      for (const key of ['first_name', 'last_name', 'city', 'bio']) form.elements[key].value = data[key] || ''
      document.querySelector('#profile-name').textContent = data.display_name || 'Mon profil'
      document.querySelector('#profile-rating').textContent = data.rating_average ? `${data.rating_average} / 5 · ${data.rating_count} avis` : ''
      const statuses = { VERIFIED: 'Photos comparées avec succès', REVIEW: 'Identité à revoir', PENDING: 'Comparaison à effectuer', REJECTED: 'Les photos ne correspondent pas' }
      document.querySelector('#verification-status').textContent = statuses[data.verification_status] || 'Comparaison à effectuer'
      document.querySelector('#face-status').textContent = data.face_login_enabled ? 'Activée avec votre consentement' : 'Facultative · désactivée'
      if (data.has_photo) await loadPhoto()
      status.textContent = ''
    } catch (error) { status.textContent = error.message }
  }

  form.addEventListener('submit', async (event) => {
    event.preventDefault()
    if (!token()) { status.textContent = 'Connectez-vous avant de modifier votre profil.'; return }
    status.textContent = 'Enregistrement…'
    try {
      const data = Object.fromEntries(new FormData(form))
      const payload = await window.CarPool.api(profileUrl, { method: 'PATCH', body: JSON.stringify(data) })
      document.querySelector('#profile-name').textContent = payload.display_name
      status.textContent = 'Profil mis à jour et enregistré.'
    } catch (error) { status.textContent = error.message }
  })

  async function updateCityFromPosition(position) {
    const now = Date.now()
    if (now - lastReverseLookup < 60000) return
    lastReverseLookup = now
    cityStatus.textContent = 'Recherche de votre ville à partir de la position GPS…'
    try {
      const { latitude, longitude } = position.coords
      const endpoint = `${window.CarPool.urls.trip}/api/v1/reverse-geocode/?lat=${encodeURIComponent(latitude)}&lon=${encodeURIComponent(longitude)}`
      const result = await window.CarPool.api(endpoint)
      if (!result.city) throw new Error('Aucune ville n’a pu être déduite de cette position.')
      if (form.elements.city.value !== result.city) {
        const saved = await window.CarPool.api(profileUrl, {
          method: 'PATCH', body: JSON.stringify({ city: result.city }),
        })
        form.elements.city.value = saved.city || result.city
      }
      cityStatus.textContent = `Ville enregistrée : ${result.city} · GPS actualisé.`
    } catch (error) { cityStatus.textContent = error.message || 'Impossible de détecter votre ville.' }
  }

  cityStart?.addEventListener('click', () => {
    if (!navigator.geolocation) { cityStatus.textContent = 'La géolocalisation n’est pas disponible sur cet appareil.'; return }
    if (cityWatchId !== null) return
    cityStatus.textContent = 'En attente de l’autorisation GPS…'
    cityWatchId = navigator.geolocation.watchPosition(updateCityFromPosition, (error) => {
      cityWatchId = null
      cityStart.classList.remove('hidden')
      cityStop?.classList.add('hidden')
      cityStatus.textContent = error.code === 1 ? 'Autorisez l’accès à la position dans votre navigateur, puis réessayez.' : 'Position GPS indisponible. Réessayez.'
    }, { enableHighAccuracy: true, maximumAge: 30000, timeout: 20000 })
    cityStart.classList.add('hidden')
    cityStop?.classList.remove('hidden')
  })

  cityStop?.addEventListener('click', () => {
    if (cityWatchId !== null) navigator.geolocation.clearWatch(cityWatchId)
    cityWatchId = null
    cityStart?.classList.remove('hidden')
    cityStop.classList.add('hidden')
    cityStatus.textContent = 'Détection GPS arrêtée. La dernière ville détectée reste enregistrée.'
  })

  photoForm?.addEventListener('submit', async (event) => {
    event.preventDefault()
    if (!token()) { status.textContent = 'Connectez-vous avant de modifier les photos.'; return }
    const photo = photoForm.elements.photo.files[0]
    const documentPhoto = photoForm.elements.document.files[0]
    if (!photo || !documentPhoto) { status.textContent = 'Choisissez la photo de profil et le recto de la CNI.'; return }
    status.textContent = 'Comparaison du selfie avec le portrait de la CNI…'
    try {
      const data = new FormData()
      data.append('photo', photo)
      data.append('document', documentPhoto)
      const response = await fetch(`${profileUrl}photo/`, {
        method: 'PUT', headers: { Authorization: `Bearer ${token()}`, Accept: 'application/json' }, body: data,
      })
      const payload = await response.json()
      if (!response.ok) throw new Error(payload.detail || 'La comparaison n’a pas abouti.')
      await loadPhoto()
      document.querySelector('#verification-status').textContent = 'Photos comparées avec succès'
      status.textContent = 'La comparaison a réussi. Les deux photos sont enregistrées dans votre profil.'
    } catch (error) { status.textContent = error instanceof Error ? error.message : 'Impossible de comparer les photos.' }
  })

  window.addEventListener('pagehide', () => {
    if (cityWatchId !== null) navigator.geolocation.clearWatch(cityWatchId)
  }, { once: true })

  loadProfile()
})()
