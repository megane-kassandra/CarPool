(() => {
  const form = document.querySelector('#recherche-trajet')
  if (!form) return

  const tripBase = document.body.dataset.tripUrl
  const inputs = [...form.querySelectorAll('[data-trip-location-field]')]
  const fields = inputs.map((input) => ({
    input,
    kind: input.dataset.tripLocationField,
    options: document.querySelector(`[data-trip-suggestions="${input.dataset.tripLocationField}"]`),
    timer: null,
    controller: null,
    version: 0,
  }))

  const close = (field) => {
    field.options.classList.add('hidden')
    field.input.setAttribute('aria-expanded', 'false')
  }

  const showMessage = (field, message, error = false) => {
    const item = document.createElement('p')
    item.className = `px-4 py-3 text-sm ${error ? 'text-red-700' : 'font-normal text-[#68746e]'}`
    item.textContent = message
    field.options.replaceChildren(item)
    field.options.classList.remove('hidden')
    field.input.setAttribute('aria-expanded', 'true')
  }

  async function search(field) {
    const query = field.input.value.trim()
    const version = ++field.version
    if (query.length < 2) {
      close(field)
      return
    }
    field.controller?.abort()
    field.controller = new AbortController()
    const other = fields.find((candidate) => candidate !== field)?.input.value.trim() || ''
    showMessage(field, 'Recherche parmi les trajets publiés…')

    try {
      const params = new URLSearchParams({ q: query, field: field.kind })
      if (other) params.set('other', other)
      const payload = await window.CarPool.api(
        `${tripBase}/api/v1/trips/suggestions/?${params}`,
        { signal: field.controller.signal },
      )
      if (version !== field.version) return
      const suggestions = payload.results || []
      field.options.replaceChildren()
      if (!suggestions.length) {
        // Les quartiers ne sont pas toujours enregistrés dans le catalogue des
        // communes. L’index OSM permet quand même de choisir le lieu recherché.
        const places = await window.CarPool.api(
          `${tripBase}/api/v1/geocode/?q=${encodeURIComponent(`${query}, Cameroon`)}`,
          { signal: field.controller.signal },
        )
        if (version !== field.version) return
        const neighborhoodTypes = new Set(['suburb', 'neighbourhood', 'quarter', 'borough', 'city_district', 'locality', 'hamlet', 'village'])
        const neighborhoods = (places.results || []).filter((place) => neighborhoodTypes.has(String(place.type || '').toLowerCase()))
        if (!neighborhoods.length) {
          showMessage(field, 'Aucun quartier trouvé. Essayez un autre nom ou une ville.')
          return
        }
        neighborhoods.forEach((place) => {
          const address = place.address || {}
          const parent = address.city || address.town || address.municipality || address.village || address.county || ''
          const suggestion = {
            label: `${place.name || place.display_name.split(',')[0]}${parent ? ` · ${parent}` : ''}`,
            value: place.name || place.display_name.split(',')[0],
            kind: 'neighborhood',
          }
          appendSuggestion(field, suggestion)
        })
        field.options.classList.remove('hidden')
        field.input.setAttribute('aria-expanded', 'true')
        return
      }

      suggestions.forEach((suggestion) => appendSuggestion(field, suggestion))
      field.options.classList.remove('hidden')
      field.input.setAttribute('aria-expanded', 'true')
    } catch (error) {
      if (error.name === 'AbortError' || version !== field.version) return
      showMessage(field, error.message || 'Les suggestions sont indisponibles.', true)
    }
  }

  const appendSuggestion = (field, suggestion) => {
    const option = document.createElement('button')
    option.type = 'button'
    option.setAttribute('role', 'option')
    option.className = 'flex w-full items-center justify-between gap-4 rounded-lg px-4 py-3 text-left text-sm hover:bg-[#edf5ef] focus:bg-[#edf5ef] focus:outline-none'
    const name = document.createElement('span')
    name.className = 'font-semibold text-[#35443b]'
    name.textContent = suggestion.label
    const count = document.createElement('span')
    count.className = 'shrink-0 text-xs text-[#68746e]'
    count.textContent = suggestion.kind === 'neighborhood'
      ? 'Quartier'
      : `${suggestion.trip_count} trajet${suggestion.trip_count > 1 ? 's' : ''}`
    option.append(name, count)
    option.addEventListener('click', () => {
      field.input.value = suggestion.value
      close(field)
      // La saisie dans l'autre champ peut maintenant utiliser ce lieu comme contexte.
      const otherField = fields.find((candidate) => candidate !== field)
      if (otherField?.input.value.trim().length >= 2) {
        window.clearTimeout(otherField.timer)
        otherField.timer = window.setTimeout(() => search(otherField), 100)
      }
    })
    field.options.append(option)
  }

  fields.forEach((field) => {
    field.input.addEventListener('input', () => {
      window.clearTimeout(field.timer)
      field.timer = window.setTimeout(() => search(field), 280)
    })
    field.input.addEventListener('focus', () => {
      if (field.input.value.trim().length >= 2) search(field)
    })
    field.input.addEventListener('keydown', (event) => {
      if (event.key === 'Escape') close(field)
      if (event.key === 'ArrowDown' && field.options.firstElementChild?.tagName === 'BUTTON') {
        event.preventDefault()
        field.options.firstElementChild.focus()
      }
    })
  })

  document.addEventListener('click', (event) => {
    fields.forEach((field) => {
      if (!field.options.contains(event.target) && event.target !== field.input) close(field)
    })
  })
})()
