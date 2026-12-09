(() => {
  const feedback = document.querySelector('#admin-feedback')
  document.querySelectorAll('[data-admin-action]').forEach((button) => button.addEventListener('click', () => {
    const messages = {
      sos: 'Ouvrez le détail depuis le service de réservation pour traiter cette alerte.',
      review: 'Le dossier affiché est une maquette. Les justificatifs ne sont pas chargés dans cette vue.',
      suspend: 'La suspension doit être confirmée depuis l’outil de modération habilité.',
      request: 'La demande de complément est prête à être prise en charge.',
      dismiss: 'Classement sans suite non appliqué : cette action doit être enregistrée par le backend.',
    }
    if (window.CarPool) window.CarPool.notify(messages[button.dataset.adminAction], feedback)
    else { feedback.textContent = messages[button.dataset.adminAction]; feedback.classList.remove('hidden') }
  }))
})()
