(() => {
  const page = document.querySelector('#reservation-history')
  if (!page) return

  const list = document.querySelector('#reservation-history-list')
  const status = document.querySelector('#reservation-history-status')
  const empty = document.querySelector('#reservation-history-empty')
  const bookingBase = document.body.dataset.bookingUrl
  const tripBase = document.body.dataset.tripUrl
  const stateLabels = {
    PENDING_PAYMENT: 'En attente de paiement',
    CONFIRMED: 'Confirmée',
    COMPLETED: 'Terminée',
    CANCELLED: 'Annulée',
    EXPIRED: 'Expirée',
  }
  const stateColors = {
    PENDING_PAYMENT: 'bg-amber-50 text-amber-800',
    CONFIRMED: 'bg-emerald-50 text-emerald-800',
    COMPLETED: 'bg-stone-100 text-stone-700',
    CANCELLED: 'bg-red-50 text-red-700',
    EXPIRED: 'bg-stone-100 text-stone-600',
  }

  const makeReservationCard = (reservation, trip) => {
    const card = document.createElement('article')
    card.className = 'rounded-2xl border border-stone-200 bg-white p-6 shadow-sm sm:p-7'
    const top = document.createElement('div')
    top.className = 'flex flex-wrap items-start justify-between gap-4'
    const routeBlock = document.createElement('div')
    routeBlock.className = 'min-w-0'
    const route = document.createElement('h2')
    route.className = 'text-xl font-extrabold sm:text-2xl'
    route.textContent = trip
      ? `${trip.origin_meeting_point || trip.origin.name} → ${trip.destination_meeting_point || trip.destination.name}`
      : 'Détails du trajet momentanément indisponibles'
    const date = document.createElement('p')
    date.className = 'mt-2 text-sm text-[#68746e]'
    date.textContent = trip?.departure_at
      ? new Intl.DateTimeFormat('fr-FR', { dateStyle: 'full', timeStyle: 'short' }).format(new Date(trip.departure_at))
      : 'Trajet CarPool'
    routeBlock.append(route, date)

    const badge = document.createElement('span')
    badge.className = `rounded-full px-3 py-1.5 text-sm font-bold ${stateColors[reservation.status] || 'bg-stone-100 text-stone-700'}`
    badge.textContent = stateLabels[reservation.status] || reservation.status
    top.append(routeBlock, badge)

    const meta = document.createElement('p')
    meta.className = 'mt-5 text-sm font-semibold text-[#59655f]'
    const total = Number(reservation.total_amount ?? reservation.seats * reservation.price_per_seat)
    meta.textContent = `${reservation.seats} place${reservation.seats > 1 ? 's' : ''} · ${total.toLocaleString('fr-FR')} FCFA · Réservation ${reservation.id.slice(0, 8)}`

    const footer = document.createElement('div')
    footer.className = 'mt-5 flex flex-wrap items-center justify-between gap-3 border-t border-stone-100 pt-4'
    const note = document.createElement('p')
    note.className = 'text-sm text-[#68746e]'
    note.textContent = reservation.is_express ? 'Prise en charge express' : 'Réservation standard'
    const details = document.createElement('a')
    details.href = `${bookingBase}/reservations/${encodeURIComponent(reservation.id)}/confirmed/`
    details.className = 'rounded-xl bg-[#08734f] px-5 py-3 text-center font-bold text-white transition hover:bg-[#075f42]'
    details.textContent = 'Voir les détails →'
    footer.append(note, details)
    card.append(top, meta, footer)
    return card
  }

  window.addEventListener('DOMContentLoaded', async () => {
    if (!window.CarPool?.getToken?.()) {
      status.textContent = 'Connectez-vous pour consulter votre historique de réservations.'
      return
    }
    try {
      const reservations = await window.CarPool.api(`${bookingBase}/api/v1/reservations/`)
      if (!reservations.length) {
        status.textContent = ''
        empty.classList.remove('hidden')
        return
      }
      const cards = await Promise.all(reservations.map(async (reservation) => {
        let trip = null
        try {
          trip = await window.CarPool.api(`${tripBase}/api/v1/trips/${encodeURIComponent(reservation.trip_id)}/`)
        } catch { /* Le lien vers les détails de réservation reste disponible. */ }
        return makeReservationCard(reservation, trip)
      }))
      list.replaceChildren(...cards)
      status.textContent = `${reservations.length} réservation${reservations.length > 1 ? 's' : ''} dans votre historique.`
    } catch (error) {
      status.textContent = error.message || 'Impossible de charger votre historique de réservations.'
    }
  })
})()
