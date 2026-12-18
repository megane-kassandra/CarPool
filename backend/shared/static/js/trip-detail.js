(() => {
  const page = document.querySelector('#trip-detail-page')
  const button = document.querySelector('#reserve-button')
  if (!button) return
  const tripId = button.dataset.tripId
  const seats = document.querySelector('#seat-count')
  const total = document.querySelector('#reservation-total')
  const status = document.querySelector('#reserve-status')
  const tripBase = document.body.dataset.tripUrl
  const bookingBase = document.body.dataset.bookingUrl
  const unitPrice = Number.parseInt(document.querySelector('[data-unit-price]')?.dataset.unitPrice || '6000', 10)
  seats?.addEventListener('change', () => { total.textContent = `${(unitPrice * Number(seats.value)).toLocaleString('fr-FR')} FCFA` })

  const ownerPanel = document.querySelector('#driver-owner-panel')
  const bookingPanel = document.querySelector('#booking-panel')
  const unavailablePanel = document.querySelector('#trip-unavailable-panel')
  const ownerStatus = document.querySelector('#driver-owner-status')
  const passengerList = document.querySelector('#owner-passengers')
  const ownerActions = document.querySelector('#owner-trip-actions')

  // Un trajet en cours ou terminé n'est pas réservable par un autre utilisateur.
  if (page?.dataset.tripStatus !== 'PUBLISHED') {
    bookingPanel.classList.add('hidden')
    unavailablePanel.classList.remove('hidden')
  }

  const makeDashboardLink = () => {
    const link = document.createElement('a')
    link.href = `${tripBase}/company/`
    link.className = 'rounded-xl bg-[#08734f] px-4 py-3 text-center font-bold text-white transition hover:bg-[#075f42]'
    link.textContent = 'Ouvrir mon espace conducteur'
    return link
  }

  async function startOwnedTrip(trip, button) {
    button.disabled = true
    button.textContent = 'Démarrage…'
    const feedback = document.querySelector('#owner-trip-feedback')
    feedback.textContent = 'Démarrage du trajet…'
    try {
      const started = await window.CarPool.api(`${tripBase}/api/v1/trips/${encodeURIComponent(trip.id)}/start/`, {
        method: 'POST', body: '{}',
      })
      document.querySelector('#driver-owner-status').textContent = 'En cours'
      button.textContent = 'Trajet démarré'
      feedback.textContent = 'Le trajet est démarré. Préparation du meilleur itinéraire routier…'
      try {
        const route = await window.CarPoolMap?.showBestTripRoute?.()
        if (!route) throw new Error('Le calcul routier est momentanément indisponible.')
        feedback.textContent = `Trajet démarré · itinéraire recommandé ${Math.round(route.fastest.duration / 60)} min / ${(route.fastest.distance / 1000).toLocaleString('fr-FR', { maximumFractionDigits: 1 })} km. Le tracé le plus court parmi les options est aussi affiché.`
      } catch (error) {
        feedback.textContent = `Trajet démarré, mais le tracé routier n’a pas pu être chargé : ${error.message}`
      }
      return started
    } catch (error) {
      feedback.textContent = error.message || 'Impossible de démarrer ce trajet.'
      button.disabled = false
      button.textContent = 'Démarrer le trajet'
    }
  }

  // La route /mine/ ne renvoie que les trajets du compte connecté : elle sert
  // à distinguer le propriétaire d'un client sans se fier à un identifiant local.
  async function showOwnerView() {
    if (!window.CarPool?.getToken?.() || !page?.dataset.tripId) return
    try {
      const mine = await window.CarPool.api(`${tripBase}/api/v1/trips/mine/`)
      const trip = mine.find((item) => item.id === page.dataset.tripId)
      if (!trip) return

      bookingPanel.classList.add('hidden')
      unavailablePanel.classList.add('hidden')
      ownerPanel.classList.remove('hidden')
      document.querySelector('#trip-detail-back').href = `${tripBase}/company/`
      document.querySelector('#trip-detail-back').textContent = '← Retour à mes trajets'
      document.querySelector('#trip-detail-kicker').textContent = 'Votre publication'
      document.querySelector('#driver-info-title').textContent = 'Vous conduisez ce trajet'
      document.querySelector('#driver-info-description').textContent = 'Voici les informations et les passagers associés à votre publication.'
      const tripStates = { PUBLISHED: 'Publié · ouvert aux réservations', IN_PROGRESS: 'En cours', COMPLETED: 'Terminé', CANCELLED: 'Annulé' }
      ownerStatus.textContent = tripStates[trip.status] || trip.status
      document.querySelector('#owner-booked-seats').textContent = String(Math.max(0, trip.seats_total - trip.seats_available))
      document.querySelector('#owner-free-seats').textContent = String(trip.seats_available)
      if (trip.status === 'PUBLISHED') {
        const startButton = document.createElement('button')
        startButton.type = 'button'
        startButton.className = 'rounded-xl bg-[#08734f] px-4 py-3 font-bold text-white transition hover:bg-[#075f42] disabled:cursor-wait disabled:opacity-60'
        startButton.textContent = 'Démarrer le trajet'
        startButton.addEventListener('click', () => startOwnedTrip(trip, startButton))
        ownerActions.replaceChildren(startButton, makeDashboardLink())
      } else {
        ownerActions.replaceChildren(makeDashboardLink())
      }

      try {
        const reservations = await window.CarPool.api(`${bookingBase}/api/v1/reservations/received/with-passengers/`)
        const joined = reservations.filter((item) => item.trip_id === trip.id && ['CONFIRMED', 'COMPLETED'].includes(item.status))
        const pendingCount = reservations.filter((item) => item.trip_id === trip.id && item.status === 'PENDING_PAYMENT').length
        const uniquePassengers = [...new Map(joined.map((item) => [item.passenger_id, item])).values()]
        passengerList.replaceChildren()

        if (!uniquePassengers.length) {
          const empty = document.createElement('p')
          empty.className = 'text-sm text-[#68746e]'
          empty.textContent = 'Aucun passager n’a encore confirmé sa réservation.'
          passengerList.append(empty)
        }

        for (const reservation of uniquePassengers) {
          const person = reservation.passenger || {}
          const card = document.createElement('div')
          card.className = 'flex items-center gap-3 rounded-xl border border-stone-200 p-3'
          const avatar = document.createElement('span')
          avatar.className = 'grid size-11 shrink-0 place-items-center overflow-hidden rounded-full bg-[#e4f1eb] font-extrabold text-[#08734f]'
          avatar.textContent = (person.display_name || 'P').trim().slice(0, 1).toUpperCase()
          const details = document.createElement('span')
          details.className = 'min-w-0'
          const name = document.createElement('span')
          name.className = 'block truncate font-bold'
          name.textContent = person.display_name || 'Passager'
          const meta = document.createElement('span')
          meta.className = 'block text-xs text-[#68746e]'
          meta.textContent = `${reservation.seats} place${reservation.seats > 1 ? 's' : ''} · ${reservation.status === 'COMPLETED' ? 'Trajet terminé' : 'Confirmée'}`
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
            } catch { /* le nom reste disponible si la photo ne charge pas */ }
          }
          passengerList.append(card)
        }

        if (pendingCount) {
          const pending = document.createElement('p')
          pending.className = 'text-sm font-semibold text-amber-700'
          pending.textContent = `${pendingCount} demande${pendingCount > 1 ? 's' : ''} en attente de paiement`
          passengerList.append(pending)
        }
      } catch (error) {
        const unavailable = document.createElement('p')
        unavailable.className = 'text-sm text-[#68746e]'
        unavailable.textContent = error.message || 'La liste des passagers est temporairement indisponible.'
        passengerList.replaceChildren(unavailable)
      }
    } catch { /* un compte qui n'est pas le propriétaire conserve la vue client */ }
  }

  window.addEventListener('DOMContentLoaded', showOwnerView)

  button.addEventListener('click', async () => {
    if (!tripId) { status.textContent = 'Cet écran est une maquette. Ouvrez un trajet publié depuis ses résultats pour réserver.'; return }
    const token = window.CarPool?.getToken?.()
    if (!token) { status.textContent = 'Connectez-vous puis revenez à ce trajet pour réserver.'; return }
    button.disabled = true
    status.textContent = 'Vérification de votre identité et des places disponibles…'
    try {
      const reservation = await window.CarPool.api(`${bookingBase}/api/v1/reservations/`, {
        method: 'POST', body: JSON.stringify({ trip_id: tripId, seats: Number(seats.value) }),
      })
      status.textContent = 'Confirmation simulée de la réservation…'
      const paid = await window.CarPool.api(`${bookingBase}/api/v1/reservations/${reservation.id}/pay/`, { method: 'POST', body: '{}' })
      const secure = location.protocol === 'https:' ? '; Secure' : ''
      document.cookie = `carpool_departure_code=${encodeURIComponent(paid.departure_code)}; Path=/; Max-Age=300; SameSite=Strict${secure}`
      // Le fragment n’est pas envoyé au serveur et fonctionne aussi si les
      // services Trajets et Réservations sont hébergés sur des origines distinctes.
      const codeFragment = new URLSearchParams({ departure_code: paid.departure_code })
      window.location.href = `${bookingBase}/reservations/${reservation.id}/confirmed/#${codeFragment}`
    } catch (error) {
      status.textContent = error.message
      if (/connect|autorisé|token|verified|vérification/i.test(error.message)) {
        status.insertAdjacentHTML('beforeend', ` <a class="font-semibold text-[#08734f] underline" href="${document.body.dataset.authUrl}/">Se connecter</a>`)
      }
    } finally { button.disabled = false }
  })
})()
