(() => {
  const list = document.querySelector('#conversation-list')
  if (!list) return
  const status = document.querySelector('#messaging-status')
  const messages = document.querySelector('#message-list')
  const form = document.querySelector('#message-form')
  const input = document.querySelector('#message-body')
  const send = form.querySelector('button')
  const search = document.querySelector('#conversation-search')
  const api = window.CarPool.api
  const base = window.CarPool.urls.messaging
  const tripBase = window.CarPool.urls.trip
  let conversations = []
  let active = null
  let refreshTimer = null
  const myId = window.CarPool.getUserId?.() || ''
  const profileNames = new Map()
  const requestedTripId = new URLSearchParams(window.location.search).get('trip') || ''

  const routeName = (trip) => trip
    ? `${trip.origin_meeting_point || trip.origin?.name || 'Départ'} → ${trip.destination_meeting_point || trip.destination?.name || 'Arrivée'}`
    : 'Trajet CarPool'

  const renderMessages = async () => {
    if (!active) return
    try {
      const data = await api(`${base}/api/v1/conversations/${active.id}/messages/`)
      const senderIds = [...new Set(data.map((item) => String(item.sender_id)).filter((id) => !profileNames.has(id)))]
      await Promise.all(senderIds.map(async (id) => {
        try {
          const profile = await api(`${window.CarPool.urls.profile}/api/v1/users/${encodeURIComponent(id)}/`)
          profileNames.set(id, profile.display_name || '')
        } catch { profileNames.set(id, '') }
      }))
      if (!data.length) {
        const empty = document.createElement('p')
        empty.className = 'text-center text-sm text-[#68746e]'
        empty.textContent = 'Aucun message dans cette conversation pour le moment.'
        messages.replaceChildren(empty)
        return
      }
      messages.replaceChildren(...data.map((item) => {
        const mine = String(item.sender_id) === myId
        const row = document.createElement('div')
        row.className = `flex ${mine ? 'justify-end' : 'justify-start'}`
        const bubble = document.createElement('article')
        bubble.className = `max-w-[85%] rounded-2xl p-4 ${mine ? 'bg-[#08734f] text-white' : 'bg-[#f0f2ef] text-[#18241f]'}`
        const sender = document.createElement('p')
        sender.className = `mb-1 text-xs font-bold ${mine ? 'text-white/75' : 'text-[#08734f]'}`
        sender.textContent = mine ? 'Vous' : profileNames.get(String(item.sender_id))
          || (String(item.sender_id) === String(active.driver_id) ? 'Conducteur' : 'Passager')
        const body = document.createElement('p')
        body.className = 'whitespace-pre-wrap break-words text-sm leading-6'
        body.textContent = item.body
        const time = document.createElement('time')
        time.className = `mt-2 block text-right text-[11px] ${mine ? 'text-white/70' : 'text-[#68746e]'}`
        time.dateTime = item.created_at
        time.textContent = new Intl.DateTimeFormat('fr-FR', { dateStyle: 'short', timeStyle: 'short' }).format(new Date(item.created_at))
        bubble.append(sender, body, time)
        row.append(bubble)
        return row
      }))
      messages.scrollTop = messages.scrollHeight
    } catch (error) { status.textContent = error.message }
  }

  const selectConversation = (conversation) => {
    active = conversation
    document.querySelector('#conversation-title').textContent = `${conversation.routeTitle || 'Trajet CarPool'} · réservation ${conversation.reservation_id.slice(0, 8)}`
    input.disabled = false; send.disabled = false
    window.clearInterval(refreshTimer)
    renderMessages()
    refreshTimer = window.setInterval(renderMessages, 8000)
  }

  const renderList = () => {
    const query = search.value.trim().toLowerCase()
    const visible = conversations.filter((item) => (!requestedTripId || item.trip_id === requestedTripId)
      && (item.reservation_id.toLowerCase().includes(query) || item.routeTitle?.toLowerCase().includes(query)))
    if (!visible.length) { list.innerHTML = '<p class="p-5 text-sm text-[#68746e]">Aucune conversation liée à vos réservations ou trajets publiés pour le moment.</p>'; return }
    list.replaceChildren(...visible.map((item) => {
      const button = document.createElement('button')
      button.type = 'button'; button.className = 'block w-full p-4 text-left hover:bg-[#f6f8f5]'
      const name = document.createElement('strong'); name.className = 'block truncate text-sm'; name.textContent = item.routeTitle || 'Trajet CarPool'
      const line = document.createElement('span'); line.className = 'mt-1 block truncate text-xs text-[#68746e]'; line.textContent = `Réservation ${item.reservation_id.slice(0, 8)}`
      button.append(name, line); button.addEventListener('click', () => selectConversation(item)); return button
    }))
  }

  search.addEventListener('input', renderList)
  form.addEventListener('submit', async (event) => {
    event.preventDefault()
    if (!active || !input.value.trim()) return
    try {
      await api(`${base}/api/v1/conversations/${active.id}/messages/`, { method: 'POST', body: JSON.stringify({ body: input.value.trim() }) })
      input.value = ''; await renderMessages()
    } catch (error) { status.textContent = error.message }
  })

  Promise.all([
    api(`${base}/api/v1/conversations/`),
    api(`${tripBase}/api/v1/trips/mine/`).catch(() => []),
  ]).then(async ([data, mine]) => {
    const ownedTrips = new Set(mine.map((trip) => trip.id))
    conversations = await Promise.all(data.map(async (conversation) => {
      try {
        const trip = ownedTrips.has(conversation.trip_id)
          ? mine.find((item) => item.id === conversation.trip_id)
          : await api(`${tripBase}/api/v1/trips/${encodeURIComponent(conversation.trip_id)}/`)
        conversation.routeTitle = routeName(trip)
        conversation.departureAt = trip.departure_at
      } catch {
        conversation.routeTitle = `Trajet · réservation ${conversation.reservation_id.slice(0, 8)}`
      }
      return conversation
    }))
    renderList()
    if (requestedTripId) {
      const conversation = conversations.find((item) => item.trip_id === requestedTripId)
      if (conversation) selectConversation(conversation)
      else status.textContent = 'Aucune conversation ouverte pour ce trajet. Elle apparaîtra ici dès que le passager aura ouvert sa réservation et envoyé un message.'
    }
  })
    .catch((error) => { list.textContent = error.message; status.textContent = 'Connectez-vous pour afficher vos conversations.' })
})()
