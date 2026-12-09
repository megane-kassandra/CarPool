(() => {
  const root = document.querySelector('#company-dashboard')
  if (!root) return
  const status = document.querySelector('#company-status')
  const rows = document.querySelector('#company-trip-rows')
  const empty = document.querySelector('#company-empty')
  const stats = document.querySelector('#company-stats')
  const tripBase = document.body.dataset.tripUrl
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
  window.addEventListener('DOMContentLoaded', async () => {
    if (!window.CarPool?.getToken?.()) { status.textContent = 'Connectez-vous pour consulter vos trajets.'; empty.classList.remove('hidden'); return }
    try {
      const trips = await window.CarPool.api(`${tripBase}/api/v1/trips/mine/`)
      rows.replaceChildren()
      const active = trips.filter((trip) => trip.status === 'PUBLISHED' || trip.status === 'IN_PROGRESS')
      stats.replaceChildren(makeStat('Trajets publiés', active.length), makeStat('Places déjà réservées', trips.reduce((total, trip) => total + trip.seats_total - trip.seats_available, 0)), makeStat('Places actuellement libres', active.reduce((total, trip) => total + trip.seats_available, 0)))
      trips.forEach((trip) => {
        const row = document.createElement('tr')
        addCell(row, date(trip.departure_at), 'whitespace-nowrap font-semibold')
        addCell(row, `${trip.origin.name} → ${trip.destination.name}`, 'font-semibold')
        addCell(row, `${trip.seats_available} / ${trip.seats_total}`)
        addCell(row, ({ PUBLISHED: 'Publié', IN_PROGRESS: 'En cours', COMPLETED: 'Terminé', CANCELLED: 'Annulé' })[trip.status] || trip.status)
        const action = document.createElement('td'); action.className = 'px-6 py-4'
        const link = document.createElement('a'); link.className = 'font-bold text-[#08734f] underline'; link.href = `${tripBase}/trips/${encodeURIComponent(trip.id)}/`; link.textContent = 'Voir'
        action.append(link); row.append(action); rows.append(row)
      })
      status.textContent = trips.length ? `${trips.length} trajet${trips.length > 1 ? 's' : ''} chargé${trips.length > 1 ? 's' : ''}.` : ''
      empty.classList.toggle('hidden', trips.length > 0)
    } catch (error) { status.textContent = error.message; empty.classList.remove('hidden') }
  })
})()
