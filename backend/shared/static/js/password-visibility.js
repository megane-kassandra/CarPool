(() => {
  document.querySelectorAll('[data-password-toggle]').forEach((button) => {
    button.addEventListener('click', () => {
      const input = document.getElementById(button.getAttribute('aria-controls'))
      if (!input) return

      const showPassword = input.type === 'password'
      input.type = showPassword ? 'text' : 'password'
      button.textContent = showPassword ? 'Masquer' : 'Afficher'
      button.setAttribute('aria-label', `${showPassword ? 'Masquer' : 'Afficher'} le mot de passe`)
      button.setAttribute('aria-pressed', String(showPassword))
    })
  })
})()
