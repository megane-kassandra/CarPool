(() => {
  const button = document.querySelector('#reserve-button')
  if (!button) return
  const tripId = button.dataset.tripId
  const seats = document.querySelector('#seat-count')
  const total = document.querySelector('#reservation-total')
  const status = document.querySelector('#reserve-status')
  const bookingBase = document.body.dataset.bookingUrl
  const profileBase = document.body.dataset.profileUrl
  const unitPrice = Number.parseInt(document.querySelector('[data-unit-price]')?.dataset.unitPrice || '6000', 10)
  seats?.addEventListener('change', () => { total.textContent = `${(unitPrice * Number(seats.value)).toLocaleString('fr-FR')} FCFA` })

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
      status.textContent = 'Paiement simulé en cours…'
      const paid = await window.CarPool.api(`${bookingBase}/api/v1/reservations/${reservation.id}/pay/`, { method: 'POST', body: '{}' })
      const secure = location.protocol === 'https:' ? '; Secure' : ''
      document.cookie = `carpool_departure_code=${encodeURIComponent(paid.departure_code)}; Path=/; Max-Age=300; SameSite=Strict${secure}`
      window.location.href = `${bookingBase}/reservations/${reservation.id}/confirmed/`
    } catch (error) {
      status.textContent = error.message
      if (/connect|autorisé|token|verified|vérification/i.test(error.message)) {
        status.insertAdjacentHTML('beforeend', ` <a class="font-semibold text-[#08734f] underline" href="${document.body.dataset.authUrl}/">Se connecter</a>`)
      }
    } finally { button.disabled = false }
  })
})()
