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
  let conversations = []
  let active = null

  const renderMessages = async () => {
    if (!active) return
    try {
      const data = await api(`${base}/api/v1/conversations/${active.id}/messages/`)
      messages.replaceChildren(...data.map((item) => {
        const bubble = document.createElement('p')
        bubble.className = 'max-w-[80%] rounded-xl bg-[#f0f2ef] p-3 text-[12px] leading-[1.45]'
        bubble.textContent = item.body
        return bubble
      }))
      messages.scrollTop = messages.scrollHeight
    } catch (error) { status.textContent = error.message }
  }

  const selectConversation = (conversation) => {
    active = conversation
    document.querySelector('#conversation-title').textContent = `Conversation · réservation ${conversation.reservation_id.slice(0, 8)}`
    input.disabled = false; send.disabled = false
    renderMessages()
  }

  const renderList = () => {
    const query = search.value.trim().toLowerCase()
    const visible = conversations.filter((item) => item.reservation_id.toLowerCase().includes(query))
    if (!visible.length) { list.innerHTML = '<p class="p-5 text-[12px] text-[#68746e]">Aucune conversation pour le moment.</p>'; return }
    list.replaceChildren(...visible.map((item) => {
      const button = document.createElement('button')
      button.type = 'button'; button.className = 'block w-full p-4 text-left hover:bg-[#f6f8f5]'
      const name = document.createElement('strong'); name.className = 'block text-[12px]'; name.textContent = `Réservation ${item.reservation_id.slice(0, 8)}`
      const line = document.createElement('span'); line.className = 'mt-1 block truncate text-[11px] text-[#68746e]'; line.textContent = item.id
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

  api(`${base}/api/v1/conversations/`).then((data) => { conversations = data; renderList() })
    .catch((error) => { list.textContent = error.message; status.textContent = 'Connectez-vous pour afficher vos conversations.' })
})()
