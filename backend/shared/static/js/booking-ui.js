(() => {
  const bookingBase = document.body.dataset.bookingUrl || ''
  const messagingBase = document.body.dataset.messagingUrl || ''
  const api = (url, options = {}) => window.CarPool.api(url, options)
  const feedback = document.querySelector('#booking-feedback')
  const notify = (message) => window.CarPool?.notify(message, feedback)
  const token = () => window.CarPool?.getToken?.() || ''
  const reservationPage = document.querySelector('#reservation-confirmation')
  const currentTripPage = document.querySelector('#current-trip-page')
  const reservationId = reservationPage?.dataset.reservationId || currentTripPage?.dataset.reservationId || ''

  const readDepartureCode = () => {
    const item = document.querySelector('#departure-code')
    const cookie = document.cookie.split('; ').find((part) => part.startsWith('carpool_departure_code='))
    if (cookie && item) {
      item.textContent = decodeURIComponent(cookie.split('=').slice(1).join('='))
      document.cookie = 'carpool_departure_code=; Path=/; Max-Age=0; SameSite=Strict'
    }
  }
  readDepartureCode()

  window.addEventListener('DOMContentLoaded', async () => {
   if (reservationPage && reservationId) {
    const loading = document.querySelector('#reservation-status-loading')
    const content = document.querySelector('#reservation-content')
    if (!token()) { if (loading) loading.textContent = 'Connectez-vous pour consulter cette réservation.'; return }
    try {
      const reservation = await api(`${bookingBase}/api/v1/reservations/${encodeURIComponent(reservationId)}/`)
      const trip = await api(`${document.body.dataset.tripUrl}/api/v1/trips/${encodeURIComponent(reservation.trip_id)}/`)
      document.querySelector('#reservation-route').textContent = `${trip.origin.name} → ${trip.destination.name}`
      document.querySelector('#reservation-meta').textContent = `${new Date(trip.departure_at).toLocaleString('fr-FR')} · ${reservation.seats} place(s) · ${Number(reservation.total_amount).toLocaleString('fr-FR')} FCFA`
      const states = { CONFIRMED: 'Confirmée', PENDING_PAYMENT: 'En attente de paiement', CANCELLED: 'Annulée', COMPLETED: 'Terminée', EXPIRED: 'Expirée' }
      document.querySelector('#reservation-status').textContent = states[reservation.status] || 'Réservation'
      document.querySelector('#reservation-state').textContent = states[reservation.status] || reservation.status
      if (loading) loading.classList.add('hidden')
      content?.classList.remove('hidden')
      readDepartureCode()
      try {
        const participant = await api(`${bookingBase}/api/v1/reservations/${encodeURIComponent(reservationId)}/participant/`)
        document.querySelector('.participant-name').textContent = participant.display_name || 'Profil indisponible'
        document.querySelector('#participant-info').textContent = participant.city || ''
        document.querySelector('#participant-rating').textContent = participant.rating_average ? `${participant.rating_average} / 5 · ${participant.rating_count} avis` : ''
        document.querySelector('#conversation-heading').textContent = `Messages avec ${participant.display_name || 'le participant'}`
      } catch { document.querySelector('.participant-name').textContent = 'Profil non disponible' }
      const conversation = await api(`${messagingBase}/api/v1/conversations/`, { method: 'POST', body: JSON.stringify({ reservation_id: reservationId }) })
        const form = document.querySelector('#message-form')
        const list = document.querySelector('#conversation')
        const refresh = () => api(`${messagingBase}/api/v1/conversations/${conversation.id}/messages/`).then((messages) => {
          const items = messages.map((message) => {
            const bubble = document.createElement('p')
            bubble.className = 'rounded-[10px] bg-[#f0f2ef] p-3'
            bubble.textContent = message.body
            return bubble
          })
          if (!items.length) { const empty = document.createElement('p'); empty.className = 'text-[#68746e]'; empty.textContent = 'Aucun message pour le moment.'; items.push(empty) }
          list.replaceChildren(...items)
        })
        refresh()
        form?.addEventListener('submit', async (event) => {
          event.preventDefault()
          const input = form.querySelector('#message-text')
          if (!input.value.trim()) return
          try {
            await api(`${messagingBase}/api/v1/conversations/${conversation.id}/messages/`, { method: 'POST', body: JSON.stringify({ body: input.value.trim() }) })
            input.value = ''; await refresh()
          } catch (error) { notify(error.message) }
        })
    } catch (error) { if (loading) loading.textContent = error.message }
   }
  })

  document.querySelectorAll('[data-action="cancel"]').forEach((button) => button.addEventListener('click', async () => {
    if (!reservationId || !token()) { notify('Connectez-vous pour gérer cette réservation.'); return }
    if (!window.confirm('Annuler cette réservation ?')) return
    try {
      await api(`${bookingBase}/api/v1/reservations/${encodeURIComponent(reservationId)}/cancel/`, { method: 'POST', body: '{}' })
      notify('Réservation annulée. Les places sont libérées.')
    } catch (error) { notify(error.message) }
  }))

  document.querySelectorAll('[data-action="report"]').forEach((button) => button.addEventListener('click', async () => {
    if (!reservationId || !token()) { notify('Connectez-vous pour envoyer un signalement.'); return }
    const description = window.prompt('Décrivez le problème rencontré :')
    if (!description?.trim()) return
    try {
      await api(`${bookingBase}/api/v1/reports/`, { method: 'POST', body: JSON.stringify({ reservation: reservationId, category: 'PERSON_MISMATCH', description: description.trim() }) })
      notify('Signalement transmis au service CarPool.')
    } catch (error) { notify(error.message) }
  }))

  document.querySelector('[data-action="safe"]')?.addEventListener('click', () => {
    document.querySelector('#stop-alert')?.classList.add('hidden')
    notify('Merci pour la confirmation. Le statut est mis à jour sur cette page.')
  })

  document.querySelector('#share-link')?.addEventListener('click', () => {
    notify('Le partage de lien externe n’est pas encore relié à un service de liens temporaires.')
  })

  document.querySelector('#sos-button')?.addEventListener('click', async () => {
    if (!reservationId || !token()) { notify('Connectez-vous à votre réservation confirmée pour envoyer une alerte.'); return }
    const send = async (latitude, longitude) => {
      try {
        await api(`${bookingBase}/api/v1/reservations/${encodeURIComponent(reservationId)}/sos/`, { method: 'POST', body: JSON.stringify({ latitude, longitude, message: 'Alerte SOS depuis le trajet en cours.' }) })
        notify('Alerte SOS transmise avec votre position.')
      } catch (error) { notify(error.message) }
    }
    if (navigator.geolocation) navigator.geolocation.getCurrentPosition(({ coords }) => send(coords.latitude, coords.longitude), () => send(null, null), { enableHighAccuracy: true, timeout: 8000 })
    else send(null, null)
  })
})()
