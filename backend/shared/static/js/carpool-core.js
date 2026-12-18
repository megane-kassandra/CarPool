(() => {
  const body = document.body
  const readCookie = (name) => document.cookie.split('; ').find((part) => part.startsWith(`${name}=`))?.slice(name.length + 1) || ''
  const clearToken = () => {
    sessionStorage.removeItem('carpool_access_token')
    sessionStorage.removeItem('carpool_refresh_token')
    localStorage.removeItem('carpool_access_token')
    document.cookie = 'carpool_access=; Path=/; Max-Age=0; SameSite=Lax'
  }
  const getToken = () => {
    const token = sessionStorage.getItem('carpool_access_token') || localStorage.getItem('carpool_access_token') || decodeURIComponent(readCookie('carpool_access'))
    if (!token) return ''
    try {
      const payload = token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/')
      const claims = JSON.parse(atob(payload.padEnd(Math.ceil(payload.length / 4) * 4, '=')))
      if (!claims.exp || claims.exp * 1000 <= Date.now()) {
        clearToken()
        return ''
      }
    } catch {
      clearToken()
      return ''
    }
    return token
  }
  const canPublishTrips = () => {
    const token = getToken()
    if (!token) return false
    try {
      const payload = token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/')
      const claims = JSON.parse(atob(payload.padEnd(Math.ceil(payload.length / 4) * 4, '=')))
      return claims.account_type === 'COMPANY'
        || (claims.account_type === 'INDIVIDUAL' && claims.individual_role === 'DRIVER')
    } catch {
      return false
    }
  }
  const getUserId = () => {
    const token = getToken()
    if (!token) return ''
    try {
      const payload = token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/')
      const claims = JSON.parse(atob(payload.padEnd(Math.ceil(payload.length / 4) * 4, '=')))
      return String(claims.user_id || claims.sub || '')
    } catch { return '' }
  }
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
  const canUseDriverViews = hasSession && canPublishTrips()
  document.querySelectorAll('[data-driver-only]').forEach((element) => {
    // Le menu conducteur n'apparaît qu'après connexion avec un rôle conducteur/compagnie.
    element.hidden = !canUseDriverViews
    element.classList.toggle('hidden', !canUseDriverViews)
  })
  document.querySelector('#guest-nav')?.classList.toggle('hidden', hasSession)
  document.querySelector('#messages-nav')?.classList.toggle('hidden', !hasSession)
  document.querySelector('#account-nav')?.classList.toggle('hidden', !hasSession)
  document.querySelector('#account-nav')?.classList.toggle('flex', hasSession)
  document.querySelector('#logout-btn')?.addEventListener('click', () => {
    clearToken()
    window.location.href = `${body.dataset.authUrl}/`
  })

  window.CarPool = {
    urls: {
      auth: body.dataset.authUrl, trip: body.dataset.tripUrl, booking: body.dataset.bookingUrl,
      messaging: body.dataset.messagingUrl, profile: body.dataset.profileUrl,
    },
    getToken,
    getUserId,
    canPublishTrips,
    saveToken,
    api,
    notify(message, element = document.querySelector('#booking-feedback')) {
      if (!element) return
      element.textContent = message
      element.classList.remove('hidden')
      window.setTimeout(() => element.classList.add('hidden'), 4500)
    },
  }

  if (hasSession) {
    window.CarPool.api(`${window.CarPool.urls.profile}/api/v1/users/me/`)
      .then(async (profile) => {
        if (!profile.has_photo) return
        const response = await fetch(`${window.CarPool.urls.profile}/api/v1/users/me/photo/`, {
          headers: { Authorization: `Bearer ${getToken()}`, Accept: 'image/*' },
        })
        if (!response.ok) return
        const avatar = document.querySelector('#account-avatar-photo')
        avatar.src = URL.createObjectURL(await response.blob())
        avatar.classList.remove('hidden')
        document.querySelector('#account-avatar-fallback')?.classList.add('hidden')
      })
      .catch(() => {})
  }
})()
