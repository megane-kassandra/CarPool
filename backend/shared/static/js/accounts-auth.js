(() => {
  const form = document.querySelector('#login-form')
  if (!form) return

  const status = document.querySelector('#login-status')
  const submit = document.querySelector('#login-submit')
  const passwordField = document.querySelector('#password-field')
  const faceField = document.querySelector('#face-capture-field')
  const phoneInput = form.elements.phone_number
  let mode = 'password'

  const setMode = (nextMode) => {
    mode = nextMode
    const face = mode === 'face'
    passwordField.classList.toggle('hidden', face)
    faceField.classList.toggle('hidden', !face)
    form.elements.password.required = !face
    form.elements.capture.required = face
    document.querySelector('#password-tab').classList.toggle('bg-white', !face)
    document.querySelector('#password-tab').classList.toggle('shadow-sm', !face)
    document.querySelector('#face-tab').classList.toggle('bg-white', face)
    document.querySelector('#face-tab').classList.toggle('shadow-sm', face)
    status.textContent = ''
  }
  document.querySelector('#password-tab').addEventListener('click', () => setMode('password'))
  document.querySelector('#face-tab').addEventListener('click', () => setMode('face'))

  form.addEventListener('submit', async (event) => {
    event.preventDefault()
    submit.disabled = true
    status.textContent = mode === 'face' ? 'Vérification du visage…' : 'Connexion…'
    try {
      let response
      if (mode === 'face') {
        const data = new FormData()
        data.append('phone_number', phoneInput.value)
        data.append('capture', form.elements.capture.files[0])
        response = await fetch(`${form.dataset.authApi}/login/face/`, { method: 'POST', body: data })
      } else {
        response = await fetch(`${form.dataset.authApi}/login/`, {
          method: 'POST', headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
          body: JSON.stringify({ phone_number: phoneInput.value, password: form.elements.password.value }),
        })
      }
      const payload = await response.json()
      if (!response.ok) throw new Error(payload.detail || 'Connexion impossible. Vérifiez vos informations.')
      window.CarPool?.saveToken(payload.access)
      sessionStorage.setItem('carpool_refresh_token', payload.refresh || '')
      localStorage.setItem('carpool_access_token', payload.access)
      document.cookie = `carpool_access=${encodeURIComponent(payload.access)}; Path=/; Max-Age=1800; SameSite=Lax${location.protocol === 'https:' ? '; Secure' : ''}`
      status.textContent = 'Connexion réussie. Votre session est ouverte.'
      window.setTimeout(() => { window.location.href = `${form.dataset.profileApi.replace('/api/v1/users', '')}/` }, 450)
    } catch (error) {
      status.textContent = error instanceof Error ? error.message : 'Service de comptes indisponible.'
    } finally {
      submit.disabled = false
    }
  })
})()
