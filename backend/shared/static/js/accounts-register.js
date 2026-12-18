(() => {
  const form = document.querySelector('#signup-form')
  if (!form) return

  const panels = [...form.querySelectorAll('.signup-panel')]
  const status = document.querySelector('#signup-status')
  const next = document.querySelector('#signup-next')
  const back = document.querySelector('#signup-back')
  const stepNumber = document.querySelector('#step-number')
  const stepTotal = document.querySelector('#step-total')
  const stepLabels = [...document.querySelectorAll('[data-step-label]')]
  const stepOrdinals = ['①', '②', '③', '④', '⑤', '⑥']
  let step = 1
  let stepPath = [1, 2, 3, 5, 6]
  let accessToken = ''
  let accountCreated = false
  let otpSent = false
  let vehicleSaved = false

  const headers = () => ({ Authorization: `Bearer ${accessToken}`, Accept: 'application/json' })
  const selectedAccountType = () => form.querySelector('[name="account_type"]:checked')?.value || 'INDIVIDUAL'
  const selectedIndividualRole = () => form.querySelector('[name="individual_role"]:checked')?.value || ''

  const updateStepPath = () => {
    const individual = selectedAccountType() === 'INDIVIDUAL'
    const rolePanel = document.querySelector('#individual-role-options')
    rolePanel.classList.toggle('hidden', !individual)
    form.querySelectorAll('[name="individual_role"]').forEach((radio) => {
      radio.disabled = !individual || accountCreated
      radio.required = individual
    })
    form.querySelectorAll('[name="account_type"]').forEach((radio) => {
      radio.disabled = accountCreated
    })
    const isDriver = individual && selectedIndividualRole() === 'DRIVER'
    const vehicleMake = form.elements.vehicle_make
    const vehicleCapacity = form.elements.vehicle_capacity
    const vehicleModel = form.elements.vehicle_model
    const vehicleRegistration = form.elements.vehicle_registration
    vehicleMake.disabled = !isDriver || vehicleSaved
    vehicleCapacity.disabled = !isDriver || vehicleSaved
    vehicleModel.disabled = !isDriver || vehicleSaved
    vehicleRegistration.disabled = !isDriver || vehicleSaved
    vehicleMake.required = isDriver && !vehicleSaved
    vehicleCapacity.required = isDriver && !vehicleSaved
    stepPath = isDriver ? [1, 2, 3, 4, 5, 6] : [1, 2, 3, 5, 6]
    stepLabels.forEach((label) => {
      const panelStep = Number(label.dataset.stepLabel)
      const position = stepPath.indexOf(panelStep)
      const visible = position >= 0
      label.classList.toggle('hidden', !visible)
      label.classList.toggle('step-current', visible && position + 1 === step)
      label.classList.toggle('step-done', visible && position + 1 < step)
      label.querySelector('[data-step-index]').textContent = stepOrdinals[position] || ''
    })
    setStep(Math.min(step, stepPath.length))
  }

  const setStep = (value) => {
    step = Math.max(1, Math.min(value, stepPath.length))
    const panelStep = stepPath[step - 1]
    stepNumber.textContent = String(step)
    stepTotal.textContent = String(stepPath.length)
    panels.forEach((panel) => panel.classList.toggle('hidden', Number(panel.dataset.step) !== panelStep))
    stepLabels.forEach((item) => {
      const position = stepPath.indexOf(Number(item.dataset.stepLabel))
      item.classList.toggle('step-current', position >= 0 && position + 1 === step)
      item.classList.toggle('step-done', position >= 0 && position + 1 < step)
    })
    back.classList.toggle('hidden', step === 1 || panelStep === 6)
    next.textContent = panelStep === 4 ? 'Enregistrer le véhicule' : panelStep === 6 ? 'Terminer' : 'Continuer'
  }

  const goToPanel = (panelStep) => {
    const pathIndex = stepPath.indexOf(panelStep)
    if (pathIndex >= 0) setStep(pathIndex + 1)
  }

  form.querySelectorAll('[name="account_type"], [name="individual_role"]').forEach((radio) => {
    radio.addEventListener('change', updateStepPath)
  })
  updateStepPath()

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
        if (selectedAccountType() === 'INDIVIDUAL' && !selectedIndividualRole()) {
          throw new Error('Choisissez d’abord le parcours Passager ou Conducteur.')
        }
        const response = await fetch(`${form.dataset.authApi}/register/`, {
          method: 'POST', headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
          body: JSON.stringify({ phone_number: form.elements.phone_number.value,
            password: form.elements.password.value,
            password_confirm: form.elements.password_confirm.value,
            account_type: selectedAccountType(),
            individual_role: selectedAccountType() === 'INDIVIDUAL' ? selectedIndividualRole() : null }),
        })
        await readPayload(response)
        accountCreated = true
        updateStepPath()
      }
      await login()
      const response = await fetch(`${form.dataset.authApi}/phone-verification/start/`, { method: 'POST', headers: headers() })
      const payload = await readPayload(response)
      otpSent = true
      status.textContent = payload.phone_verified
        ? 'Votre numéro est déjà confirmé.'
        : payload.delivery === 'terminal'
          ? 'Code généré. Consultez le terminal du service Auth.'
          : 'Code envoyé par SMS. Vérifiez vos messages.'
    } catch (error) { status.textContent = error.message }
  })

  const imageFields = {
    photo: {
      input: document.querySelector('#signup-photo'),
      card: document.querySelector('#photo-preview-card'),
      image: document.querySelector('#photo-preview-thumb'),
      name: document.querySelector('#photo-name'),
      title: 'Photo de profil',
    },
    document: {
      input: document.querySelector('#signup-document'),
      card: document.querySelector('#document-preview-card'),
      image: document.querySelector('#document-preview-thumb'),
      name: document.querySelector('#document-name'),
      title: 'Recto de la CNI',
    },
  }
  const previewDialog = document.querySelector('#image-preview-dialog')
  const fullPreview = document.querySelector('#image-preview-full')
  const previewTitle = document.querySelector('#image-preview-title')
  const objectUrls = {}

  const removeImage = (kind) => {
    const field = imageFields[kind]
    if (objectUrls[kind]) URL.revokeObjectURL(objectUrls[kind])
    delete objectUrls[kind]
    field.input.value = ''
    field.image.removeAttribute('src')
    field.name.textContent = ''
    field.card.classList.add('hidden')
    field.card.classList.remove('flex')
  }

  Object.entries(imageFields).forEach(([kind, field]) => {
    field.input.addEventListener('change', () => {
      const file = field.input.files[0]
      status.textContent = ''
      if (!file) {
        removeImage(kind)
        return
      }
      if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type)) {
        removeImage(kind)
        status.textContent = 'Format non accepté. Choisissez une image JPEG, PNG ou WebP.'
        return
      }
      if (file.size > 10 * 1024 * 1024) {
        removeImage(kind)
        status.textContent = 'Image trop lourde. La taille maximale est de 10 Mo.'
        return
      }
      if (objectUrls[kind]) URL.revokeObjectURL(objectUrls[kind])
      objectUrls[kind] = URL.createObjectURL(file)
      field.image.src = objectUrls[kind]
      field.name.textContent = file.name
      field.card.classList.remove('hidden')
      field.card.classList.add('flex')
    })
  })

  document.querySelectorAll('[data-file-remove]').forEach((button) => {
    button.addEventListener('click', () => {
      removeImage(button.dataset.fileRemove)
      status.textContent = 'Image retirée. Vous pouvez en choisir une autre.'
    })
  })

  document.querySelectorAll('[data-preview-open]').forEach((button) => {
    button.addEventListener('click', () => {
      const field = imageFields[button.dataset.previewOpen]
      if (!objectUrls[button.dataset.previewOpen]) return
      previewTitle.textContent = `Aperçu · ${field.title}`
      fullPreview.src = objectUrls[button.dataset.previewOpen]
      fullPreview.alt = `Aperçu agrandi · ${field.title}`
      previewDialog.showModal()
    })
  })

  document.querySelector('#image-preview-close').addEventListener('click', () => previewDialog.close())
  previewDialog.addEventListener('click', (event) => {
    if (event.target === previewDialog) previewDialog.close()
  })

  back.addEventListener('click', () => { if (step > 1) setStep(step - 1) })
  next.addEventListener('click', async () => {
    status.textContent = ''
    const panelStep = stepPath[step - 1]
    if (panelStep === 6) {
      window.location.href = `${form.dataset.authApi.replace('/api/v1/auth', '')}/`
      return
    }

    next.disabled = true
    try {
      if (panelStep === 1) {
        if (selectedAccountType() === 'INDIVIDUAL' && !selectedIndividualRole()) {
          throw new Error('Choisissez Passager ou Conducteur pour votre compte particulier.')
        }
        setStep(2)
        status.textContent = 'Saisissez votre numéro et envoyez le code de confirmation.'
        return
      }
      if (panelStep === 2) {
        if (!accountCreated) throw new Error('Envoyez le code pour créer votre compte et démarrer la vérification.')
        if (!otpSent) throw new Error('Envoyez d’abord le code de vérification.')
        const response = await fetch(`${form.dataset.authApi}/phone-verification/confirm/`, {
          method: 'POST', headers: { ...headers(), 'Content-Type': 'application/json' },
          body: JSON.stringify({ code: form.elements.otp_code.value }),
        })
        await readPayload(response)
        await login()
        setStep(step + 1)
        status.textContent = 'Numéro confirmé.'
        return
      }
      if (panelStep === 3) {
        const photo = form.elements.photo.files[0]
        const documentFront = form.elements.document.files[0]
        const faceConsent = form.elements.face_consent
        if (!photo || !documentFront) throw new Error('La photo de profil et le recto de la CNI sont obligatoires.')
        const data = new FormData()
        data.append('photo', photo)
        data.append('document', documentFront)
        const response = await fetch(`${form.dataset.profileApi}/me/photo/`, { method: 'PUT', headers: headers(), body: data })
        const verification = await readPayload(response)
        if (verification.verification_status !== 'VERIFIED') throw new Error('La comparaison doit réussir avant de continuer.')
        faceConsent.disabled = false
        document.querySelector('#face-login-availability').textContent = 'Vous pouvez activer la connexion par visage avec votre accord. Cette option reste facultative.'
        document.querySelector('#verification-result').textContent = verification.verification_status === 'VERIFIED'
          ? 'La comparaison faciale a confirmé que les deux photos vous représentent. Votre photo de profil et la CNI sont enregistrées dans votre profil.'
          : 'La comparaison n’a pas pu être confirmée.'
        goToPanel(selectedAccountType() === 'INDIVIDUAL' && selectedIndividualRole() === 'DRIVER' ? 4 : 5)
        status.textContent = selectedIndividualRole() === 'DRIVER'
          ? 'Comparaison réussie. Enregistrez maintenant les informations de votre véhicule.'
          : 'Comparaison réussie. Vous pouvez choisir si vous souhaitez aussi activer la connexion par visage.'
        return
      }
      if (panelStep === 4) {
        const make = form.elements.vehicle_make
        const capacity = form.elements.vehicle_capacity
        if (!make.reportValidity() || !capacity.reportValidity()) return
        if (!vehicleSaved) {
          document.querySelector('#signup-vehicle-status').textContent = 'Enregistrement du véhicule…'
          const response = await fetch(`${form.dataset.tripApi}/vehicles/`, {
            method: 'POST',
            headers: { ...headers(), 'Content-Type': 'application/json' },
            body: JSON.stringify({
              make: make.value.trim(),
              capacity: Number(capacity.value),
              model_name: form.elements.vehicle_model.value.trim(),
              registration: form.elements.vehicle_registration.value.trim() || null,
            }),
          })
          await readPayload(response)
          vehicleSaved = true
          updateStepPath()
        }
        document.querySelector('#signup-vehicle-status').textContent = 'Véhicule enregistré. Il sera disponible pour vos publications.'
        document.querySelector('#signup-finish-path').textContent = 'Votre compte conducteur peut rechercher et réserver des trajets, et publier vos propres trajets.'
        setStep(step + 1)
        return
      }
      if (panelStep === 5) {
        if (form.elements.face_consent.checked) {
          const response = await fetch(`${form.dataset.profileApi}/me/face-login/`, {
            method: 'PUT', headers: { ...headers(), 'Content-Type': 'application/json' },
            body: JSON.stringify({ enabled: true, consent: true }),
          })
          await readPayload(response)
        }
        if (selectedAccountType() === 'COMPANY') {
          document.querySelector('#signup-finish-path').textContent = 'Votre compte compagnie peut gérer son espace et ses trajets.'
        } else if (selectedIndividualRole() === 'PASSENGER') {
          document.querySelector('#signup-finish-path').textContent = 'Votre compte passager peut rechercher et réserver des trajets. La publication est réservée aux conducteurs.'
        } else if (!vehicleSaved) {
          document.querySelector('#signup-finish-path').textContent = 'Votre compte conducteur peut rechercher et réserver. Vous pourrez enregistrer un véhicule depuis le parcours de publication.'
        }
        setStep(step + 1)
      }
    } catch (error) {
      status.textContent = error instanceof Error ? error.message : 'Impossible de poursuivre.'
    } finally {
      next.disabled = false
    }
  })
})()
