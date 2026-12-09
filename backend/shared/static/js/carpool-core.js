(() => {
  const body = document.body
  const readCookie = (name) => document.cookie.split('; ').find((part) => part.startsWith(`${name}=`))?.slice(name.length + 1) || ''
  const getToken = () => sessionStorage.getItem('carpool_access_token') || localStorage.getItem('carpool_access_token') || decodeURIComponent(readCookie('carpool_access'))
  const saveToken = (token) => {
    sessionStorage.setItem('carpool_access_token', token)
    localStorage.setItem('carpool_access_token', token)
    const secure = window.location.protocol === 'https:' ? '; Secure' : ''
    document.cookie = `carpool_access=${encodeURIComponent(token)}; Path=/; Max-Age=1800; SameSite=Lax${secure}`
  }
  const api = async (url, options = {}) => {
    const headers = new Headers(options.headers || {})
    const token = getToken()
    if (token && !headers.has('Authorization')) headers.set('Authorization', `Bearer ${token}`)
    if (options.body && !(options.body instanceof FormData) && !headers.has('Content-Type')) headers.set('Content-Type', 'application/json')
    headers.set('Accept', 'application/json')
    const response = await fetch(url, { ...options, headers })
    let payload = null
    try { payload = await response.json() } catch { /* photo or empty response */ }
    if (!response.ok) {
      const message = payload?.detail || (payload && Object.values(payload).flat().join(' ')) || `Requête refusée (${response.status}).`
      throw new Error(message)
    }
    return payload
  }

  const hasSession = Boolean(getToken())
  document.querySelector('#guest-nav')?.classList.toggle('hidden', hasSession)
  document.querySelector('#account-nav')?.classList.toggle('hidden', !hasSession)
  document.querySelector('#account-nav')?.classList.toggle('flex', hasSession)

  window.CarPool = {
    urls: {
      auth: body.dataset.authUrl, trip: body.dataset.tripUrl, booking: body.dataset.bookingUrl,
      messaging: body.dataset.messagingUrl, profile: body.dataset.profileUrl,
    },
    getToken,
    saveToken,
    api,
    notify(message, element = document.querySelector('#booking-feedback')) {
      if (!element) return
      element.textContent = message
      element.classList.remove('hidden')
      window.setTimeout(() => element.classList.add('hidden'), 4500)
    },
  }
})()
