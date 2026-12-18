(() => {
  const form = document.querySelector('#publish-trip-form')
  if (!form) return

  const status = document.querySelector('#publish-status')
  const preview = document.querySelector('#publish-preview-title')
  const routeStatus = document.querySelector('#route-estimate-status')
  const priceInput = form.elements.price
  const vehicleStatus = document.querySelector('#vehicle-status')
  const vehicleSelect = form.elements.vehicle
  const vehiclePanel = document.querySelector('#vehicle-registration-panel')
  const vehicleToggle = document.querySelector('#show-vehicle-form')
  const saveVehicleButton = document.querySelector('#save-vehicle')
  const tripBase = document.body.dataset.tripUrl
  // Champs servant à enregistrer un véhicule depuis cette page.
  const vehicleFields = {
    make: form.elements.vehicle_make,
    capacity: form.elements.vehicle_capacity,
    model: form.elements.vehicle_model,
    registration: form.elements.vehicle_registration,
  }
  const localityFields = {
    origin: {
      input: form.elements.origin,
      options: document.querySelector('#origin-locality-options'),
      areaInput: form.elements.origin_meeting_point,
      areaOptions: document.querySelector('#origin-area-options'),
      areaSelected: null,
      selected: null,
    },
    destination: {
      input: form.elements.destination,
      options: document.querySelector('#destination-locality-options'),
      areaInput: form.elements.destination_meeting_point,
      areaOptions: document.querySelector('#destination-area-options'),
      areaSelected: null,
      selected: null,
    },
  }
  const pricePerKm = Math.max(1, Number(form.dataset.pricePerKm) || 50)
  let localities = []
  // Incrémente à chaque changement de ville pour ignorer les anciennes réponses réseau.
  let estimateVersion = 0
  let routeEstimate = null

  // Un particulier passager ne doit pas voir ni utiliser le formulaire de publication.
  if (window.CarPool?.getToken?.() && !window.CarPool.canPublishTrips?.()) {
    form.classList.add('hidden')
    status.textContent = 'La publication est réservée aux conducteurs particuliers et aux compagnies.'
    return
  }

  // Met à jour l'aperçu quand l'horaire, les villes, les places ou le prix changent.
  const updatePreview = () => {
    const data = new FormData(form)
    const origin = routeEstimate?.start.label || localityFields.origin.selected?.name
    const destination = routeEstimate?.end.label || localityFields.destination.selected?.name
    preview.textContent = origin && destination
      ? `${data.get('time') || ''} ${origin} → ${destination}`
      : 'Renseignez les détails du voyage'
    const meta = document.querySelector('#publish-preview-meta')
    if (meta) {
      meta.textContent = [
        data.get('date'),
        data.get('seats') && `${data.get('seats')} place(s)`,
        data.get('price') && `${data.get('price')} FCFA / place`,
      ].filter(Boolean).join(' · ') || 'Date, places et tarif apparaîtront ici.'
    }
  }

  // Active les champs du véhicule seulement pendant son ajout.
  const showVehicleForm = (visible) => {
    vehiclePanel.classList.toggle('hidden', !visible)
    vehicleFields.make.disabled = !visible
    vehicleFields.make.required = visible
    vehicleFields.capacity.disabled = !visible
    vehicleFields.capacity.required = visible
    vehicleFields.model.disabled = !visible
    vehicleFields.registration.disabled = !visible
    vehicleToggle.textContent = visible ? 'Fermer le formulaire véhicule' : '+ Enregistrer un véhicule'
  }

  // Ignore les accents pendant la recherche : « Edea » trouve aussi « Édéa ».
  const normalize = (value) => value.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLocaleLowerCase()
  // OSM renvoie parfois les régions en anglais alors que le catalogue CarPool est en français.
  const regionAliases = {
    centre: 'centre', east: 'est', adamawa: 'adamoua', north: 'nord',
    'far north': 'extreme nord', 'extreme nord': 'extreme nord', littoral: 'littoral',
    west: 'ouest', 'north west': 'nord ouest', 'nord ouest': 'nord ouest',
    'south west': 'sud ouest', 'sud ouest': 'sud ouest', south: 'sud',
    est: 'est', adamoua: 'adamoua',
  }
  const normalizeRegion = (value) => regionAliases[normalize(value).replace(/[-_]/g, ' ').trim()] || ''

  const closeLocalityOptions = (field) => {
    field.options.classList.add('hidden')
    field.input.setAttribute('aria-expanded', 'false')
  }

  const closeAreaOptions = (field) => {
    field.areaOptions.classList.add('hidden')
    field.areaInput.setAttribute('aria-expanded', 'false')
  }

  const selectLocality = (field, locality) => {
    field.selected = locality
    field.searchContext = locality
    field.areaSelected = null
    field.neighborhoodSearchVersion = (field.neighborhoodSearchVersion || 0) + 1
    field.input.value = locality.name
    field.areaInput.value = ''
    field.areaInput.disabled = false
    closeLocalityOptions(field)
    closeAreaOptions(field)
    field.input.setCustomValidity('')
    updatePreview()
    estimateRoute()
  }

  // Quand l'utilisateur choisit un quartier dans la liste des villes, on garde sa commune parente.
  const selectNeighborhood = (field, place, parent) => {
    const label = place.name || place.display_name.split(',')[0].trim()
    field.selected = parent
    field.searchContext = parent
    field.areaSelected = {
      label: label.slice(0, 160),
      latitude: Number(Number(place.lat).toFixed(6)),
      longitude: Number(Number(place.lon).toFixed(6)),
    }
    field.input.value = `${label} · ${parent.name}`
    field.areaInput.value = label
    field.areaInput.disabled = false
    field.areaInput.setCustomValidity('')
    field.neighborhoodSearchVersion = (field.neighborhoodSearchVersion || 0) + 1
    closeLocalityOptions(field)
    closeAreaOptions(field)
    updatePreview()
    estimateRoute()
  }

  // Recherche les points de rendez-vous autour de la commune choisie avec OpenStreetMap.
  const searchAreaOptions = async (field) => {
    const query = field.areaInput.value.trim()
    const version = (field.areaSearchVersion || 0) + 1
    field.areaSearchVersion = version
    field.areaSelected = null
    routeEstimate = null
    priceInput.value = ''
    updatePreview()
    if (!field.selected || query.length < 2) {
      closeAreaOptions(field)
      routeStatus.textContent = query.length === 1 ? 'Saisissez au moins deux lettres pour rechercher un lieu.' : ''
      return
    }

    field.areaOptions.replaceChildren()
    const loading = document.createElement('p')
    loading.className = 'px-4 py-3 text-sm font-normal text-[#68746e]'
    loading.textContent = 'Recherche des lieux…'
    field.areaOptions.append(loading)
    field.areaOptions.classList.remove('hidden')
    field.areaInput.setAttribute('aria-expanded', 'true')
    try {
      const places = await searchPlaces(query, [field.selected.name, field.selected.region])
      if (version !== field.areaSearchVersion) return
      field.areaOptions.replaceChildren()
      if (!places.length) {
        const empty = document.createElement('p')
        empty.className = 'px-4 py-3 text-sm font-normal text-[#68746e]'
        empty.textContent = 'Aucun lieu trouvé. Essayez un autre nom ou un repère proche.'
        field.areaOptions.append(empty)
        return
      }
      places.forEach((place) => {
        const option = document.createElement('button')
        option.type = 'button'
        option.setAttribute('role', 'option')
        option.className = 'block w-full rounded-lg px-4 py-3 text-left text-sm font-semibold text-[#35443b] hover:bg-[#edf5ef] focus:bg-[#edf5ef] focus:outline-none'
        option.textContent = place.display_name
        option.addEventListener('click', () => {
          const label = place.name || place.display_name.split(',')[0].trim()
          field.areaSearchVersion += 1
          window.clearTimeout(field.areaSearchTimer)
          field.areaSelected = {
            label: label.slice(0, 160),
            // L'API Directions valide les coordonnées avec au plus six décimales.
            latitude: Number(Number(place.lat).toFixed(6)),
            longitude: Number(Number(place.lon).toFixed(6)),
          }
          field.areaInput.value = label
          field.areaInput.setCustomValidity('')
          closeAreaOptions(field)
          estimateRoute()
        })
        field.areaOptions.append(option)
      })
    } catch (error) {
      if (version !== field.areaSearchVersion) return
      field.areaOptions.replaceChildren()
      const message = document.createElement('p')
      message.className = 'px-4 py-3 text-sm font-normal text-red-700'
      message.textContent = error.message
      field.areaOptions.append(message)
    }
  }

  // Les villes et quartiers partagent un seul menu; une étiquette indique leur type.
  const renderLocalityOptions = (field, neighborhoodResults = []) => {
    const query = normalize(field.input.value.trim())
    const cityResults = localities
      .filter((item) => normalize(`${item.name} ${item.region}`).includes(query))
      .map((locality) => ({ kind: 'city', name: locality.name, locality, parent: locality }))
    const seen = new Set(cityResults.map(({ name }) => normalize(name)))
    const neighborhoodOptions = neighborhoodResults.filter(({ place }) => {
      const key = place.osm_id != null ? `${place.osm_type}:${place.osm_id}` : normalize(place.name || '')
      if (seen.has(key) || seen.has(normalize(place.name || ''))) return false
      seen.add(key)
      return true
    }).map(({ place, parent }) => ({
      kind: 'neighborhood',
      name: place.name || place.display_name.split(',')[0].trim(),
      parent,
      place,
    }))
    const matches = [...cityResults, ...neighborhoodOptions]
      .sort((a, b) => normalize(a.name).localeCompare(normalize(b.name), 'fr'))
      .slice(0, 40)

    field.options.replaceChildren()
    if (!matches.length) {
      const empty = document.createElement('p')
      empty.className = 'px-4 py-3 text-sm font-normal text-[#68746e]'
      empty.textContent = localities.length ? 'Aucun résultat géographique trouvé.' : 'Chargement des villes…'
      field.options.append(empty)
    } else {
      matches.forEach((match) => {
        const option = document.createElement('button')
        option.type = 'button'
        option.setAttribute('role', 'option')
        option.className = 'flex w-full items-center justify-between gap-3 rounded-lg px-4 py-3 text-left text-sm font-semibold text-[#35443b] hover:bg-[#edf5ef] focus:bg-[#edf5ef] focus:outline-none'
        const name = document.createElement('span')
        name.textContent = match.name
        const category = document.createElement('span')
        category.className = 'shrink-0 text-xs font-medium text-[#68746e]'
        const isNamedNeighborhood = match.kind === 'neighborhood'
          && ['suburb', 'neighbourhood', 'quarter', 'borough'].includes((match.place.type || '').toLowerCase())
        category.textContent = match.kind === 'city'
          ? `Ville · ${match.locality.region || 'Cameroun'}`
          : `${isNamedNeighborhood ? 'Quartier' : 'Localité'} · ${match.parent.name}`
        option.append(name, category)
        option.addEventListener('click', () => {
          if (match.kind === 'city') selectLocality(field, match.locality)
          else selectNeighborhood(field, match.place, match.parent)
        })
        field.options.append(option)
      })
    }
    field.options.classList.remove('hidden')
    field.input.setAttribute('aria-expanded', 'true')
  }

  const parentLocalityFor = (place) => {
    const address = place.address || {}
    // Nominatim peut décrire Yaoundé comme « Communauté urbaine de Yaoundé »
    // et placer le quartier dans city_district, suburb ou county.
    const parentNames = [
      address.city, address.town, address.municipality, address.village,
      address.city_district, address.suburb, address.county,
    ].filter(Boolean)
    for (const name of parentNames) {
      const normalizedName = normalize(name)
      const parent = localities.find((locality) => {
        const normalizedLocality = normalize(locality.name)
        return normalizedName === normalizedLocality || normalizedName.includes(normalizedLocality)
      })
      if (parent) return parent
    }
    // OSM peut écrire « Communauté urbaine de Douala » ou « Yaoundé V ».
    const segments = place.display_name.split(',').map((part) => normalize(part.trim()))
    const region = normalizeRegion(address.state || address.region || '')
    return [...localities].sort((a, b) => b.name.length - a.name.length).find((locality) => {
      const localityRegion = normalizeRegion(locality.region || '')
      if (region && localityRegion && region !== localityRegion) return false
      const name = normalize(locality.name)
      return segments.some((segment) => segment === name
        || segment.endsWith(` de ${name}`)
        || ` ${segment} `.includes(` ${name} `))
    }) || null
  }

  // Les lieux du menu de quartier doivent être habités; on écarte stades et parkings.
  const neighborhoodTypes = new Set([
    'suburb', 'neighbourhood', 'quarter', 'borough', 'locality', 'hamlet', 'village',
  ])
  const isNeighborhoodResult = (place) => {
    const address = place.address || {}
    return neighborhoodTypes.has((place.type || '').toLowerCase())
      || ['suburb', 'neighbourhood', 'quarter', 'city_district', 'borough'].some((key) => address[key])
  }

  const neighborhoodsFor = (places, preferredParent = null) => places
    .filter(isNeighborhoodResult)
    .map((place) => {
      const detected = parentLocalityFor(place)
      // Certains résultats OSM omettent leur commune dans addressdetails. Si la
      // recherche a été faite dans une commune connue, on conserve ce contexte.
      const namedInResult = preferredParent && normalize(place.display_name).includes(normalize(preferredParent.name))
      return { place, parent: detected || (namedInResult ? preferredParent : null) }
    })
    .filter(({ place, parent }) => parent && normalize(place.name || '') !== normalize(parent.name))

  const searchPlacesInLocality = async (query, locality) => {
    const params = new URLSearchParams({
      q: [query, locality.name, locality.region, 'Cameroon'].filter(Boolean).join(', '),
    })
    const response = await fetchWithRateLimitRetry(`${tripBase}/api/v1/geocode/?${params}`)
    return response.results || []
  }

  // Ajoute les quartiers OSM sous les communes pour qu'ils soient aussi sélectionnables directement.
  const searchNeighborhoods = async (field) => {
    const query = field.input.value.trim()
    const version = (field.neighborhoodSearchVersion || 0) + 1
    field.neighborhoodSearchVersion = version
    if (query.length < 2) return
    try {
      // La commune choisie sert de contexte, même si l'utilisateur remplace son nom
      // par celui du quartier dans le champ de recherche.
      const context = field.searchContext ? [field.searchContext.name, field.searchContext.region] : []
      let places = await searchPlaces(query, context)
      if (version !== field.neighborhoodSearchVersion) return
      // Les types OSM varient; les POI (stades, parkings...) ne sont pas des quartiers.
      const preferredParent = field.searchContext || field.selected
      let parents = neighborhoodsFor(places, preferredParent)
      // Une adresse OSM peut mal renseigner sa commune; si le résultat localisé
      // n'a pas de quartier, on refait la recherche nationale avant d'afficher « vide ».
      if (!parents.length && context.length) {
        places = await searchPlaces(query)
        if (version !== field.neighborhoodSearchVersion) return
        parents = neighborhoodsFor(places, preferredParent)
      }
      // Si le nom seul est trop ambigu pour Nominatim, cherche le quartier
      // dans les communes desservies, en commençant par les principaux centres.
      if (!parents.length && localities.length) {
        const priority = ['Yaoundé', 'Douala', 'Bafoussam', 'Bamenda', 'Garoua', 'Maroua', 'Ngaoundéré']
        const orderedLocalities = [
          ...priority.map((name) => localities.find((item) => normalize(item.name) === normalize(name))).filter(Boolean),
        ].filter((item) => !context.some((name) => normalize(name) === normalize(item.name)))
        if (field.neighborhoodLoading) {
          field.neighborhoodLoading.textContent = 'Recherche du quartier dans les communes desservies…'
        }
        for (const locality of orderedLocalities) {
          places = await searchPlacesInLocality(query, locality)
          if (version !== field.neighborhoodSearchVersion) return
          parents = neighborhoodsFor(places, locality)
          if (parents.length) break
        }
      }
      // Le menu présente villes et quartiers ensemble, triés par nom.
      field.neighborhoodLoading?.remove()
      renderLocalityOptions(field, parents)
    } catch (error) {
      if (version !== field.neighborhoodSearchVersion) return
      field.neighborhoodLoading?.remove()
      renderLocalityOptions(field)
      const message = document.createElement('p')
      message.className = 'px-4 py-2 text-xs font-normal text-[#68746e]'
      message.textContent = `Recherche OSM indisponible : ${error.message}`
      field.options.append(message)
    }
  }

  // Toute modification du texte annule la sélection précédente : il faut choisir une option.
  Object.values(localityFields).forEach((field) => {
    field.input.addEventListener('focus', () => renderLocalityOptions(field))
    field.input.addEventListener('input', () => {
      // On conserve la commune choisie pour rechercher « Omnisport » dans Yaoundé,
      // même lorsque le champ ne contient ensuite que le nom du quartier.
      if (field.selected) field.searchContext = field.selected
      const typedLocality = localities.find((item) => normalize(item.name) === normalize(field.input.value.trim()))
      if (typedLocality) field.searchContext = typedLocality
      field.selected = null
      field.areaSelected = null
      field.areaInput.value = ''
      field.areaInput.disabled = true
      field.areaSearchVersion = (field.areaSearchVersion || 0) + 1
      field.neighborhoodSearchVersion = (field.neighborhoodSearchVersion || 0) + 1
      field.input.setCustomValidity('Sélectionnez une ville dans la liste proposée.')
      priceInput.value = ''
      routeEstimate = null
      routeStatus.textContent = ''
      updatePreview()
      renderLocalityOptions(field)
      window.clearTimeout(field.neighborhoodSearchTimer)
      field.neighborhoodLoading?.remove()
      field.neighborhoodLoading = null
      if (field.input.value.trim().length >= 2) {
        const searching = document.createElement('p')
        searching.className = 'px-4 py-3 text-sm font-normal text-[#68746e]'
        searching.textContent = 'Recherche de villes et quartiers dans OpenStreetMap…'
        field.neighborhoodLoading = searching
        field.options.append(searching)
      }
      field.neighborhoodSearchTimer = window.setTimeout(() => searchNeighborhoods(field), 700)
      estimateVersion += 1
    })
    field.input.addEventListener('keydown', (event) => {
      if (event.key === 'Escape') closeLocalityOptions(field)
      if (event.key === 'ArrowDown' && field.options.firstElementChild?.tagName === 'BUTTON') {
        event.preventDefault()
        field.options.firstElementChild.focus()
      }
    })

    // Un point saisi doit être choisi dans les résultats OSM pour récupérer ses coordonnées.
    field.areaInput.addEventListener('input', () => {
      field.areaSelected = null
      routeEstimate = null
      priceInput.value = ''
      estimateVersion += 1
      field.areaInput.setCustomValidity(field.areaInput.value.trim()
        ? 'Choisissez le point de rendez-vous dans les résultats OpenStreetMap.'
        : '')
      if (!field.areaInput.value.trim()) {
        estimateRoute()
        return
      }
      window.clearTimeout(field.areaSearchTimer)
      field.areaSearchTimer = window.setTimeout(() => searchAreaOptions(field), 700)
    })
    field.areaInput.addEventListener('focus', () => {
      if (field.areaInput.value.trim().length >= 2) searchAreaOptions(field)
    })
    field.areaInput.addEventListener('keydown', (event) => {
      if (event.key === 'Escape') closeAreaOptions(field)
      if (event.key === 'ArrowDown' && field.areaOptions.firstElementChild?.tagName === 'BUTTON') {
        event.preventDefault()
        field.areaOptions.firstElementChild.focus()
      }
    })
  })

  document.addEventListener('click', (event) => {
    Object.values(localityFields).forEach((field) => {
      if (!field.options.contains(event.target) && event.target !== field.input) closeLocalityOptions(field)
      if (!field.areaOptions.contains(event.target) && event.target !== field.areaInput) closeAreaOptions(field)
    })
  })

  // Nominatim et OSRM limitent la fréquence des appels; on respecte le délai Retry-After.
  const fetchWithRateLimitRetry = async (url, options = {}) => {
    for (let attempt = 0; attempt < 4; attempt += 1) {
      const response = await fetch(url, options)
      if (response.status === 429 && attempt < 3) {
        const delay = Math.max(1, Number(response.headers.get('Retry-After')) || 1)
        await new Promise((resolve) => window.setTimeout(resolve, delay * 1000))
        continue
      }
      let payload = {}
      try { payload = await response.json() } catch { /* empty response */ }
      if (!response.ok) {
        const detail = payload.detail || Object.entries(payload).map(([key, messages]) => {
          const text = Array.isArray(messages) ? messages.join(' ') : String(messages)
          return `${key} : ${text}`
        }).join(' ')
        throw new Error(detail || `La requête OpenStreetMap a échoué (${response.status}).`)
      }
      return payload
    }
    throw new Error('Le service OpenStreetMap est occupé. Réessayez dans quelques instants.')
  }

  // Essaie aussi le singulier/pluriel : OSM référence par exemple « Omnisports » au pluriel.
  const searchPlaces = async (query, context = []) => {
    const variants = [query]
    const words = query.trim().split(/\s+/)
    const lastWord = words.at(-1) || ''
    if (lastWord.length >= 4) {
      words[words.length - 1] = lastWord.endsWith('s') ? lastWord.slice(0, -1) : `${lastWord}s`
      variants.push(words.join(' '))
    }
    const results = []
    for (const variant of new Set(variants)) {
      const params = new URLSearchParams({ q: [variant, ...context, 'Cameroon'].filter(Boolean).join(', ') })
      const response = await fetchWithRateLimitRetry(`${tripBase}/api/v1/geocode/?${params}`)
      results.push(...(response.results || []))
      // Il faut toujours interroger les deux formes : « Omnisport » peut d'abord
      // renvoyer un stade homonyme et masquer le quartier OSM « Omnisports ».
    }
    const seen = new Set()
    return results.filter((place) => {
      const key = place.display_name || `${place.name}:${place.lat}:${place.lon}`
      if (seen.has(key)) return false
      seen.add(key)
      return true
    })
  }

  // Convertit le nom officiel d'une commune en coordonnées nécessaires au calcul routier.
  const geocodeLocality = async (locality) => {
    const params = new URLSearchParams({ q: [locality.name, locality.region, 'Cameroon'].filter(Boolean).join(', ') })
    const result = await fetchWithRateLimitRetry(`${tripBase}/api/v1/geocode/?${params}`)
    const place = result.results?.[0]
    if (!place) throw new Error(`OpenStreetMap ne trouve pas ${locality.name}.`)
    return {
      latitude: Number(Number(place.lat).toFixed(6)),
      longitude: Number(Number(place.lon).toFixed(6)),
    }
  }

  // Un point de rendez-vous choisi fournit ses coordonnées; sinon, on utilise le centre de la commune.
  const coordinatesFor = async (field) => {
    if (field.areaInput.value.trim() && !field.areaSelected) {
      throw new Error('Choisissez le point de rendez-vous dans les suggestions ou effacez ce champ.')
    }
    if (field.areaSelected) return field.areaSelected
    const point = await geocodeLocality(field.selected)
    return { ...point, label: field.selected.name }
  }

  // Géocode les deux villes, demande à OSRM la distance, puis calcule le tarif par place.
  const estimateRoute = async () => {
    const origin = localityFields.origin.selected
    const destination = localityFields.destination.selected
    const currentVersion = ++estimateVersion
    priceInput.value = ''
    routeEstimate = null
    if (!origin || !destination) {
      routeStatus.textContent = ''
      return
    }
    routeStatus.textContent = 'Calcul de la distance routière avec OpenStreetMap…'
    try {
      const start = await coordinatesFor(localityFields.origin)
      if (currentVersion !== estimateVersion) return
      const end = await coordinatesFor(localityFields.destination)
      if (currentVersion !== estimateVersion) return
      if (origin.id === destination.id
          && start.latitude === end.latitude
          && start.longitude === end.longitude) {
        throw new Error('Pour un trajet dans une même ville, choisissez deux points de rendez-vous différents.')
      }
      const route = await fetchWithRateLimitRetry(`${tripBase}/api/v1/directions/`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify({
          origin_latitude: start.latitude,
          origin_longitude: start.longitude,
          destination_latitude: end.latitude,
          destination_longitude: end.longitude,
        }),
      })
      if (currentVersion !== estimateVersion) return
      const distanceMeters = Number(route.routes?.[0]?.distance)
      if (!Number.isFinite(distanceMeters) || distanceMeters <= 0) throw new Error('Aucun itinéraire routier trouvé entre ces villes.')
      const distanceKm = distanceMeters / 1000
      // Tarif = distance × taux configuré, arrondi aux 100 FCFA supérieurs (minimum 500).
      const price = Math.max(500, Math.ceil((distanceKm * pricePerKm) / 100) * 100)
      priceInput.value = String(price)
      routeEstimate = { start, end, distanceKm, price }
      routeStatus.textContent = `Distance routière : ${distanceKm.toFixed(1)} km · estimation : ${pricePerKm} FCFA/km, arrondie aux 100 FCFA supérieurs.`
      updatePreview()
    } catch (error) {
      if (currentVersion !== estimateVersion) return
      routeEstimate = null
      routeStatus.textContent = `${error.message} Le prix ne peut pas être calculé pour le moment.`
      updatePreview()
    }
  }

  // Le conducteur ne peut proposer que des places disponibles dans le véhicule choisi.
  const updateSeats = () => {
    const selected = vehicleSelect.selectedOptions[0]
    const capacity = Number(selected?.dataset.capacity || 0)
    const seats = form.elements.seats
    seats.replaceChildren(new Option('Choisir', ''))
    for (let count = 1; count < capacity; count += 1) {
      seats.add(new Option(`${count} place${count > 1 ? 's' : ''}`, String(count)))
    }
    updatePreview()
  }

  const addVehicleOption = (vehicle) => {
    const option = new Option(
      `${vehicle.make}${vehicle.model_name ? ` ${vehicle.model_name}` : ''} · ${vehicle.capacity} places`,
      vehicle.id,
    )
    option.dataset.vehicleId = vehicle.id
    option.dataset.capacity = vehicle.capacity
    vehicleSelect.add(option)
    vehicleSelect.value = vehicle.id
    updateSeats()
  }

  // Charge les véhicules du compte; si aucun n'existe, ouvre le formulaire d'ajout.
  const loadVehicles = async () => {
    const token = window.CarPool?.getToken?.()
    if (!token) {
      vehicleSelect.replaceChildren(new Option('Connectez-vous pour charger vos véhicules', ''))
      return
    }
    try {
      const vehicles = await window.CarPool.api(`${tripBase}/api/v1/vehicles/`)
      vehicleSelect.replaceChildren(new Option('Choisir un véhicule', ''))
      vehicles.forEach(addVehicleOption)
      if (vehicles.length) {
        vehicleSelect.value = ''
        updateSeats()
      } else {
        showVehicleForm(true)
        vehicleStatus.textContent = 'Ajoutez la marque et le nombre de places pour continuer.'
      }
    } catch (error) {
      vehicleSelect.replaceChildren(new Option('Impossible de charger les véhicules', ''))
      vehicleStatus.textContent = error.message
    }
  }

  // La liste provient des communes actives du service Trajets, pas d'une saisie libre.
  const loadLocalities = async () => {
    try {
      localities = await window.CarPool.api(`${tripBase}/api/v1/locations/`)
      Object.values(localityFields).forEach((field) => {
        if (document.activeElement === field.input) renderLocalityOptions(field)
      })
    } catch (error) {
      routeStatus.textContent = `Impossible de charger la liste des communes : ${error.message}`
    }
  }

  vehicleToggle.addEventListener('click', () => {
    showVehicleForm(vehiclePanel.classList.contains('hidden'))
    if (!vehiclePanel.classList.contains('hidden')) vehicleFields.make.focus()
  })

  vehicleSelect.addEventListener('change', updateSeats)
  form.addEventListener('input', updatePreview)
  form.addEventListener('change', updatePreview)

  // Enregistre les informations minimales du véhicule et l'ajoute au choix de publication.
  saveVehicleButton.addEventListener('click', async () => {
    const token = window.CarPool?.getToken?.()
    if (!token) {
      vehicleStatus.textContent = 'Connectez-vous pour enregistrer un véhicule.'
      return
    }
    if (!vehicleFields.make.reportValidity() || !vehicleFields.capacity.reportValidity()) return

    saveVehicleButton.disabled = true
    vehicleStatus.textContent = 'Enregistrement du véhicule…'
    try {
      const vehicle = await window.CarPool.api(`${tripBase}/api/v1/vehicles/`, {
        method: 'POST',
        body: JSON.stringify({
          make: vehicleFields.make.value.trim(),
          capacity: Number(vehicleFields.capacity.value),
          model_name: vehicleFields.model.value.trim(),
          registration: vehicleFields.registration.value.trim() || null,
        }),
      })
      addVehicleOption(vehicle)
      vehicleStatus.textContent = 'Véhicule enregistré. Sélectionnez le nombre de places du trajet, puis publiez.'
      showVehicleForm(false)
      vehicleFields.make.value = ''
      vehicleFields.capacity.value = ''
      vehicleFields.model.value = ''
      vehicleFields.registration.value = ''
    } catch (error) {
      vehicleStatus.textContent = error.message
    } finally {
      saveVehicleButton.disabled = false
    }
  })

  // La publication envoie les identifiants des communes sélectionnées et le tarif estimé.
  form.addEventListener('submit', async (event) => {
    event.preventDefault()
    const token = window.CarPool?.getToken?.()
    if (!token) {
      status.textContent = 'Connectez-vous pour publier un trajet.'
      return
    }
    const fields = new FormData(form)
    status.textContent = 'Préparation du trajet…'
    try {
      const origin = localityFields.origin.selected
      const destination = localityFields.destination.selected
      if (!origin || !destination || !priceInput.value || !routeEstimate) throw new Error('Choisissez le départ et la destination dans les listes pour calculer le prix automatiquement.')

      const vehicleId = vehicleSelect.selectedOptions[0]?.dataset.vehicleId
      if (!vehicleId) throw new Error('Enregistrez puis sélectionnez votre véhicule avant de publier le trajet.')
      const departureAt = new Date(`${fields.get('date')}T${fields.get('time')}`).toISOString()
      // Les libellés et coordonnées gardent les points choisis pour la carte et le détail.
      const published = await window.CarPool.api(`${tripBase}/api/v1/trips/`, {
        method: 'POST',
        body: JSON.stringify({
          origin: origin.id,
          destination: destination.id,
          origin_meeting_point: routeEstimate.start.label,
          destination_meeting_point: routeEstimate.end.label,
          origin_latitude: routeEstimate.start.latitude,
          origin_longitude: routeEstimate.start.longitude,
          destination_latitude: routeEstimate.end.latitude,
          destination_longitude: routeEstimate.end.longitude,
          departure_at: departureAt,
          price_per_seat: Number(priceInput.value),
          seats_total: Number(fields.get('seats')),
          vehicle_id: vehicleId,
          express_enabled: fields.get('express') === 'on',
        }),
      })
      status.textContent = 'Trajet publié.'
      window.location.href = `${tripBase}/trips/${published.id}/`
    } catch (error) {
      status.textContent = error.message
    }
  })

  loadVehicles()
  loadLocalities()
})()
