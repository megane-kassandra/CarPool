(() => {
  const form = document.querySelector('#publish-trip-form')
  if (!form) return
  const status = document.querySelector('#publish-status')
  const preview = document.querySelector('#publish-preview-title')
  const tripBase = document.body.dataset.tripUrl
  const updatePreview = () => {
    const data = new FormData(form)
    const origin = data.get('origin')?.trim()
    const destination = data.get('destination')?.trim()
    preview.textContent = origin && destination ? `${data.get('time') || ''} ${origin} → ${destination}` : 'Renseignez les détails du voyage'
    const meta = document.querySelector('#publish-preview-meta')
    if (meta) meta.textContent = [data.get('date'), data.get('seats') && `${data.get('seats')} place(s)`, data.get('price') && `${data.get('price')} FCFA / place`].filter(Boolean).join(' · ') || 'Date, places et tarif apparaîtront ici.'
  }
  form.addEventListener('input', updatePreview)
  form.addEventListener('change', updatePreview)
  form.addEventListener('submit', async (event) => {
    event.preventDefault()
    const token = window.CarPool?.getToken?.()
    if (!token) { status.textContent = 'Connectez-vous pour publier un trajet.'; return }
    const fields = new FormData(form)
    status.textContent = 'Vérification du permis, du véhicule et du trajet…'
    try {
      const localities = await window.CarPool.api(`${tripBase}/api/v1/locations/`)
      const origin = localities.find((place) => place.name.toLowerCase() === fields.get('origin').trim().toLowerCase())
      const destination = localities.find((place) => place.name.toLowerCase() === fields.get('destination').trim().toLowerCase())
      if (!origin || !destination) throw new Error('Choisissez deux communes présentes dans les communes desservies.')
      const vehicleSelect = form.elements.vehicle
      const vehicleId = vehicleSelect.selectedOptions[0]?.dataset.vehicleId
      if (!vehicleId) throw new Error('Aucun véhicule vérifié n’est disponible pour votre compte.')
      const departureAt = new Date(`${fields.get('date')}T${fields.get('time')}`).toISOString()
      const published = await window.CarPool.api(`${tripBase}/api/v1/trips/`, {
        method: 'POST', body: JSON.stringify({ origin: origin.id, destination: destination.id, departure_at: departureAt,
          price_per_seat: Number(String(fields.get('price')).replace(/\D/g, '')),
          seats_total: Number(fields.get('seats')), vehicle_id: vehicleId, express_enabled: fields.get('express') === 'on' }),
      })
      status.textContent = 'Trajet publié.'
      window.location.href = `${tripBase}/trips/${published.id}/`
    } catch (error) { status.textContent = error.message }
  })

  window.addEventListener('DOMContentLoaded', () => {
    if (!window.CarPool?.getToken?.()) return
    window.CarPool.api(`${tripBase}/api/v1/vehicles/`).then((vehicles) => {
      const select = form.elements.vehicle
      select.replaceChildren()
      vehicles.filter((vehicle) => vehicle.status === 'VERIFIED').forEach((vehicle) => {
        const option = document.createElement('option')
        option.value = `${vehicle.make} ${vehicle.model_name}`
        option.dataset.vehicleId = vehicle.id
        option.dataset.capacity = vehicle.capacity
        option.textContent = `${vehicle.make} ${vehicle.model_name} · ${vehicle.registration} · vérifié`
        select.append(option)
      })
      if (!select.options.length) { const option = document.createElement('option'); option.textContent = 'Aucun véhicule vérifié'; select.append(option) }
      select.addEventListener('change', () => {
        const capacity = Number(select.selectedOptions[0]?.dataset.capacity || 0)
        const seats = form.elements.seats
        seats.replaceChildren(new Option('Choisir', ''))
        for (let count = 1; count < capacity; count += 1) seats.add(new Option(`${count} place${count > 1 ? 's' : ''}`, String(count)))
        updatePreview()
      })
    }).catch((error) => { status.textContent = error.message })
  })
})()
