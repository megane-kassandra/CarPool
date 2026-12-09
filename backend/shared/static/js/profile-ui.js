(() => {
  const form = document.querySelector('#profile-form')
  if (!form) return
  const status = document.querySelector('#profile-status')
  const profileUrl = `${form.dataset.profileApi}/me/`
  const token = () => window.CarPool?.getToken?.() || localStorage.getItem('carpool_access_token') || ''

  async function loadProfile() {
    if (!token()) { status.textContent = 'Connectez-vous pour consulter et modifier votre profil.'; return }
    try {
      const response = await fetch(profileUrl, { headers: { Authorization: `Bearer ${token()}`, Accept: 'application/json' } })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || 'Profil indisponible.')
      for (const key of ['first_name', 'last_name', 'city', 'bio']) form.elements[key].value = data[key] || ''
      document.querySelector('#profile-name').textContent = data.display_name || 'Mon profil'
      document.querySelector('#profile-rating').textContent = data.rating_average ? `${data.rating_average} / 5 · ${data.rating_count} avis` : ''
      const statuses = { VERIFIED: 'Identité vérifiée', REVIEW: 'Dossier en revue', PENDING: 'Vérification à compléter', REJECTED: 'Document refusé' }
      document.querySelector('#verification-status').textContent = statuses[data.verification_status] || 'Vérification à compléter'
      document.querySelector('#face-status').textContent = data.face_login_enabled ? 'Activée avec votre consentement' : 'Facultative · désactivée'
      status.textContent = ''
    } catch (error) { status.textContent = error.message }
  }

  form.addEventListener('submit', async (event) => {
    event.preventDefault()
    if (!token()) { status.textContent = 'Connectez-vous avant de modifier votre profil.'; return }
    status.textContent = 'Enregistrement…'
    try {
      const data = Object.fromEntries(new FormData(form))
      const response = await fetch(profileUrl, { method: 'PATCH', headers: { Authorization: `Bearer ${token()}`, 'Content-Type': 'application/json', Accept: 'application/json' }, body: JSON.stringify(data) })
      const payload = await response.json()
      if (!response.ok) throw new Error(payload.detail || 'Profil non enregistré.')
      document.querySelector('#profile-name').textContent = payload.display_name
      status.textContent = 'Profil mis à jour.'
    } catch (error) { status.textContent = error.message }
  })

  loadProfile()
})()
