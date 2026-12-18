(() => {
  const root = document.querySelector('#company-dashboard')
  if (!root) return
  const status = document.querySelector('#company-status')
  const rows = document.querySelector('#company-trip-rows')
  const empty = document.querySelector('#company-empty')
  const stats = document.querySelector('#company-stats')
  const gpsPanel = document.querySelector('#driver-gps-panel')
  const gpsTitle = document.querySelector('#driver-gps-title')
  const tripIdInput = document.querySelector('#tracking-trip-id')
  const shareButton = document.querySelector('#share-toggle')
  const tripBase = document.body.dataset.tripUrl
  const bookingBase = document.body.dataset.bookingUrl
  const messagingBase = document.body.dataset.messagingUrl
  let selectedTripId = ''

  const date = (value) => new Intl.DateTimeFormat('fr-FR', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(value))
  const makeStat = (label, value) => {
    const card = document.createElement('article')
    card.className = 'rounded-2xl border border-stone-200 bg-white p-6 shadow-sm'
    const title = document.createElement('p'); title.className = 'text-sm font-semibold text-[#68746e]'; title.textContent = label
    const number = document.createElement('p'); number.className = 'mt-2 text-4xl font-extrabold text-[#14211b]'; number.textContent = String(value)
    card.append(title, number); return card
  }
  const addCell = (row, text, extraClass = '') => {
    const cell = document.createElement('td'); cell.className = `px-6 py-4 text-base ${extraClass}`; cell.textContent = text; row.append(cell)
  }
  const makeButton = (label, action) => {
    const button = document.createElement('button')
    button.type = 'button'
    button.className = 'rounded-lg bg-[#08734f] px-3 py-2 font-bold text-white hover:bg-[#075f42] disabled:opacity-60'
    button.textContent = label
    button.addEventListener('click', action)
    return button
  }

  // Les photos passent par l'API des réservations, qui vérifie le lien conducteur-passager.
  async function makePassengerList(reservations) {
    const list = document.createElement('div')
    list.className = 'flex min-w-[220px] flex-col gap-2'
    const joined = reservations.filter((reservation) => ['CONFIRMED', 'COMPLETED'].includes(reservation.status))
    const pending = reservations.filter((reservation) => reservation.status === 'PENDING_PAYMENT')
    if (!joined.length && !pending.length) {
      const emptyText = document.createElement('span')
      emptyText.className = 'text-sm text-[#68746e]'
      emptyText.textContent = 'Aucun passager inscrit'
      list.append(emptyText)
      return list
    }

    const stateLabels = { CONFIRMED: 'Confirmée', COMPLETED: 'Terminée' }
    for (const reservation of joined) {
      const person = reservation.passenger || {}
      const card = document.createElement('div')
      card.className = 'flex items-center gap-3 rounded-xl border border-stone-200 bg-white px-3 py-2'
      const avatar = document.createElement('span')
      avatar.className = 'grid size-10 shrink-0 place-items-center overflow-hidden rounded-full bg-[#e4f1eb] font-extrabold text-[#08734f]'
      avatar.textContent = (person.display_name || 'P').trim().slice(0, 1).toUpperCase()
      const details = document.createElement('span')
      details.className = 'min-w-0'
      const name = document.createElement('span')
      name.className = 'block max-w-[220px] truncate font-bold text-[#18241f]'
      name.textContent = person.display_name || 'Passager'
      const meta = document.createElement('span')
      meta.className = 'block text-xs text-[#68746e]'
      meta.textContent = `${reservation.seats} place${reservation.seats > 1 ? 's' : ''} · ${stateLabels[reservation.status]}`
      details.append(name, meta)
      card.append(avatar, details)

      if (person.has_photo) {
        try {
          const response = await fetch(`${bookingBase}/api/v1/reservations/${encodeURIComponent(reservation.id)}/participants/${encodeURIComponent(reservation.passenger_id)}/photo/`, {
            headers: { Authorization: `Bearer ${window.CarPool.getToken()}`, Accept: 'image/*' },
          })
          if (response.ok) {
            const photo = document.createElement('img')
            photo.className = 'size-full object-cover'
            photo.alt = `Photo de ${person.display_name || 'ce passager'}`
            photo.src = URL.createObjectURL(await response.blob())
            avatar.replaceChildren(photo)
          }
        } catch { /* le nom reste affiché si la photo est temporairement indisponible */ }
      }
      list.append(card)
    }
    if (pending.length) {
      const pendingLine = document.createElement('p')
      pendingLine.className = 'text-sm font-semibold text-amber-700'
      pendingLine.textContent = `${pending.length} demande${pending.length > 1 ? 's' : ''} en attente de confirmation`
      list.append(pendingLine)
    }
    return list
  }

  function selectTripForGps(trip) {
    if (shareButton.textContent.startsWith('Arrêter')) {
      status.textContent = 'Arrêtez le partage GPS en cours avant de sélectionner un autre trajet.'
      return
    }
    selectedTripId = trip.id
    tripIdInput.value = trip.id
    gpsTitle.textContent = `${trip.origin_meeting_point || trip.origin.name} → ${trip.destination_meeting_point || trip.destination.name}`
    gpsPanel.classList.remove('hidden')
    window.dispatchEvent(new Event('carpool:map-visible'))
    gpsPanel.scrollIntoView({ behavior: 'smooth', block: 'start' })
    document.querySelector('#tracking-status').textContent = 'Partage désactivé. Activez-le pour transmettre votre position aux passagers confirmés.'
  }

  async function startTrip(trip) {
    const button = [...rows.querySelectorAll('[data-start-trip]')].find((item) => item.dataset.startTrip === trip.id)
    const feedback = [...rows.querySelectorAll('[data-start-feedback]')].find((item) => item.dataset.startFeedback === trip.id)
    if (button) { button.disabled = true; button.textContent = 'Démarrage…' }
    status.textContent = 'Démarrage du trajet…'
    if (feedback) feedback.textContent = ''
    try {
      await window.CarPool.api(`${tripBase}/api/v1/trips/${encodeURIComponent(trip.id)}/start/`, { method: 'POST', body: '{}' })
      selectedTripId = trip.id
      await loadTrips()
      const started = await window.CarPool.api(`${tripBase}/api/v1/trips/${encodeURIComponent(trip.id)}/`)
      selectTripForGps(started)
      status.textContent = 'Trajet démarré. Activez le partage GPS pour afficher votre position aux passagers.'
    } catch (error) {
      status.textContent = error.message || 'Impossible de démarrer ce trajet.'
      if (feedback) feedback.textContent = error.message || 'Impossible de démarrer ce trajet.'
      if (button) { button.disabled = false; button.textContent = 'Démarrer le trajet' }
    }
  }

  async function loadTrips() {
    const trips = await window.CarPool.api(`${tripBase}/api/v1/trips/mine/`)
    let reservations = []
    let reservationsError = ''
    try {
      // Cette API ne renvoie que les réservations des trajets du conducteur connecté.
      reservations = await window.CarPool.api(`${bookingBase}/api/v1/reservations/received/with-passengers/`)
    } catch (error) {
      reservationsError = error.message || 'Les passagers sont momentanément indisponibles.'
    }
    rows.replaceChildren()
    const active = trips.filter((trip) => trip.status === 'PUBLISHED' || trip.status === 'IN_PROGRESS')
    stats.replaceChildren(
      makeStat('Trajets publiés', active.length),
      makeStat('Places déjà réservées', trips.reduce((total, trip) => total + trip.seats_total - trip.seats_available, 0)),
      makeStat('Places actuellement libres', active.reduce((total, trip) => total + trip.seats_available, 0)),
    )
    for (const trip of trips) {
      const row = document.createElement('tr')
      addCell(row, date(trip.departure_at), 'whitespace-nowrap font-semibold')
      addCell(row, `${trip.origin_meeting_point || trip.origin.name} → ${trip.destination_meeting_point || trip.destination.name}`, 'font-semibold')
      addCell(row, `${trip.seats_available} / ${trip.seats_total}`)
      addCell(row, ({ PUBLISHED: 'Publié', IN_PROGRESS: 'En cours', COMPLETED: 'Terminé', CANCELLED: 'Annulé' })[trip.status] || trip.status)
      const passengerCell = document.createElement('td'); passengerCell.className = 'px-4 py-4 align-top'
      const tripReservations = reservations.filter((reservation) => reservation.trip_id === trip.id)
      passengerCell.append(await makePassengerList(tripReservations))
      row.append(passengerCell)
      const action = document.createElement('td'); action.className = 'px-6 py-4'
      const controls = document.createElement('div'); controls.className = 'flex flex-wrap items-center gap-3'
      const link = document.createElement('a'); link.className = 'font-bold text-[#08734f] underline'; link.href = `${tripBase}/trips/${encodeURIComponent(trip.id)}/`; link.textContent = 'Voir'
      controls.append(link)
      const messagesLink = document.createElement('a')
      messagesLink.className = 'font-bold text-[#08734f] underline'
      messagesLink.href = `${messagingBase}/?trip=${encodeURIComponent(trip.id)}`
      messagesLink.textContent = 'Messages'
      controls.append(messagesLink)
      if (trip.status === 'PUBLISHED') {
        const start = makeButton('Démarrer le trajet', () => startTrip(trip))
        start.dataset.startTrip = trip.id
        controls.append(start)
      } else if (trip.status === 'IN_PROGRESS') {
        controls.append(makeButton('Partager le GPS', () => selectTripForGps(trip)))
      }
      action.append(controls)
      if (trip.status === 'PUBLISHED') {
        const startFeedback = document.createElement('p')
        startFeedback.className = 'mt-2 max-w-[240px] text-sm text-amber-700'
        startFeedback.dataset.startFeedback = trip.id
        action.append(startFeedback)
      }
      row.append(action); rows.append(row)
    }
    status.textContent = trips.length
      ? `${trips.length} trajet${trips.length > 1 ? 's' : ''} chargé${trips.length > 1 ? 's' : ''}.${reservationsError ? ` Passagers : ${reservationsError}` : ''}`
      : ''
    empty.classList.toggle('hidden', trips.length > 0)
    if (selectedTripId) {
      const selected = trips.find((trip) => trip.id === selectedTripId && trip.status === 'IN_PROGRESS')
      if (selected && !tripIdInput.value) selectTripForGps(selected)
    }
  }

  window.addEventListener('DOMContentLoaded', async () => {
    if (!window.CarPool?.getToken?.()) { status.textContent = 'Connectez-vous pour consulter vos trajets.'; empty.classList.remove('hidden'); return }
    try { await loadTrips() }
    catch (error) { status.textContent = error.message; empty.classList.remove('hidden') }
  })
})()
