(() => {
  const form = document.querySelector('#signup-form')
  if (!form) return

  const panels = [...form.querySelectorAll('.signup-panel')]
  const status = document.querySelector('#signup-status')
  const next = document.querySelector('#signup-next')
  const back = document.querySelector('#signup-back')
  const stepNumber = document.querySelector('#step-number')
  let step = 1
  let accessToken = ''
  let accountCreated = false
  let otpSent = false

  const headers = () => ({ Authorization: `Bearer ${accessToken}`, Accept: 'application/json' })
  const setStep = (value) => {
    step = value
    stepNumber.textContent = String(step)
    panels.forEach((panel) => panel.classList.toggle('hidden', Number(panel.dataset.step) !== step))
    document.querySelectorAll('[data-step-label]').forEach((item) => {
      item.classList.toggle('step-current', Number(item.dataset.stepLabel) === step)
      item.classList.toggle('step-done', Number(item.dataset.stepLabel) < step)
    })
    back.classList.toggle('hidden', step === 1 || step === 5)
    next.textContent = step === 5 ? 'Terminer' : step === 4 ? 'Envoyer pour vérification' : 'Continuer'
  }

  async function readPayload(response) {
    let payload = {}
    try { payload = await response.json() } catch { /* empty response */ }
    if (!response.ok) {
      const detail = payload.detail || Object.values(payload).flat().join(' ')
      throw new Error(detail || 'La demande n’a pas abouti.')
    }
    return payload
  }

  async function login() {
    const response = await fetch(`${form.dataset.authApi}/login/`, {
      method: 'POST', headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify({ phone_number: form.elements.phone_number.value, password: form.elements.password.value }),
    })
    const tokens = await readPayload(response)
    accessToken = tokens.access
    window.CarPool?.saveToken(accessToken)
    sessionStorage.setItem('carpool_access_token', accessToken)
    localStorage.setItem('carpool_access_token', accessToken)
    document.cookie = `carpool_access=${encodeURIComponent(accessToken)}; Path=/; Max-Age=1800; SameSite=Lax${location.protocol === 'https:' ? '; Secure' : ''}`
  }

  document.querySelector('#otp-send').addEventListener('click', async () => {
    status.textContent = 'Envoi du code…'
    try {
      if (!accountCreated) {
        const response = await fetch(`${form.dataset.authApi}/register/`, {
          method: 'POST', headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
          body: JSON.stringify({ phone_number: form.elements.phone_number.value,
            password: form.elements.password.value,
            password_confirm: form.elements.password_confirm.value,
            account_type: form.elements.account_type.value }),
        })
        await readPayload(response)
        accountCreated = true
      }
      await login()
      const response = await fetch(`${form.dataset.authApi}/phone-verification/start/`, { method: 'POST', headers: headers() })
      const payload = await readPayload(response)
      otpSent = true
      status.textContent = payload.phone_verified ? 'Votre numéro est déjà confirmé.' : 'Code envoyé. Vérifiez vos SMS.'
    } catch (error) { status.textContent = error.message }
  })

  document.querySelector('[name="photo"]').addEventListener('change', (event) => {
    document.querySelector('#photo-name').textContent = event.target.files[0]?.name ? `Photo sélectionnée · ${event.target.files[0].name}` : ''
  })

  back.addEventListener('click', () => { if (step > 1) setStep(step - 1) })
  next.addEventListener('click', async () => {
    status.textContent = ''
    if (step === 5) {
      window.location.href = `${form.dataset.authApi.replace('/api/v1/auth', '')}/`
      return
    }

    next.disabled = true
    try {
      if (step === 1) {
        setStep(2)
        status.textContent = 'Saisissez votre numéro et envoyez le code de confirmation.'
        return
      }
      if (step === 2) {
        if (!accountCreated) throw new Error('Envoyez le code pour créer votre compte et démarrer la vérification.')
        if (!otpSent) throw new Error('Envoyez d’abord le code de vérification.')
        const response = await fetch(`${form.dataset.authApi}/phone-verification/confirm/`, {
          method: 'POST', headers: { ...headers(), 'Content-Type': 'application/json' },
          body: JSON.stringify({ code: form.elements.otp_code.value }),
        })
        await readPayload(response)
        await login()
        setStep(3)
        status.textContent = 'Numéro confirmé.'
        return
      }
      if (step === 3) {
        if (!form.elements.photo.files[0] || !form.elements.document.files[0]) throw new Error('Ajoutez la photo 4x4 et le document requis.')
        const data = new FormData()
        data.append('photo', form.elements.photo.files[0])
        data.append('document', form.elements.document.files[0])
        const response = await fetch(`${form.dataset.profileApi}/me/photo/`, { method: 'PUT', headers: headers(), body: data })
        await readPayload(response)
        setStep(4)
        status.textContent = 'Documents envoyés au service de vérification.'
        return
      }
      if (step === 4) {
        if (form.elements.face_consent.checked) {
          const response = await fetch(`${form.dataset.profileApi}/me/face-login/`, {
            method: 'PUT', headers: { ...headers(), 'Content-Type': 'application/json' },
            body: JSON.stringify({ enabled: true, consent: true }),
          })
          await readPayload(response)
        }
        setStep(5)
      }
    } catch (error) {
      status.textContent = error instanceof Error ? error.message : 'Impossible de poursuivre.'
    } finally {
      next.disabled = false
    }
  })
})()
