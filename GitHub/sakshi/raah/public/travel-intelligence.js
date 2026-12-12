function createTravelIntelligence({
  requestJson, duration, node, nearbySamples, showPlaceMarker, addNearbyStop, actualSpend, setStops, useFasterPath
}) {
  const get = id => document.getElementById(id);
  const interest = get('smart-interest');
  const visitTime = get('smart-time');
  const search = get('smart-search');
  const optimize = get('smart-optimize');
  const status = get('smart-status');
  const cards = get('smart-list');
  const complete = get('complete-trip');
  const analyticsStatus = get('analytics-status');
  const metrics = get('analytics-metrics');
  const log = get('analytics-log');
  const storageKey = 'raah.completed-trips.v1';
  const money = new Intl.NumberFormat('en-IN',{style:'currency',currency:'INR',maximumFractionDigits:0});
  const number = new Intl.NumberFormat('en-IN',{maximumFractionDigits:1});
  const emissions = {car:.17,motorcycle:.10,bicycle:0,walking:0};
  let active;
  let pending;
  let history = [];

  try {
    history = JSON.parse(localStorage.getItem(storageKey) || '[]');
    if (!Array.isArray(history)) history = [];
    const preferences = JSON.parse(localStorage.getItem('raah.travel-preferences.v1') || '{}');
    if ([...interest.options].some(option => option.value === preferences.interest)) interest.value = preferences.interest;
    if ([...visitTime.options].some(option => option.value === preferences.time)) visitTime.value = preferences.time;
  } catch {
    analyticsStatus.textContent = 'Trip history could not be read in this browser.';
  }

  function renderDashboard() {
    const locations = new Map();
    const categories = new Map();
    let distance = 0, spending = 0, withExpenses = 0, carbon = 0, withDistance = 0;
    const increment = (map,key) => map.set(key,(map.get(key) ?? 0) + 1);
    for (const trip of history) {
      for (const place of new Set(trip.places)) increment(locations,place);
      if (trip.category) increment(categories,trip.category);
      if (trip.km !== null) {
        distance += trip.km;
        carbon += trip.carbon;
        withDistance++;
      }
      if (trip.actual !== null) {
        spending += trip.actual;
        withExpenses++;
      }
    }
    const mostCommon = map => [...map].sort((a,b) => b[1] - a[1] || a[0].localeCompare(b[0])).slice(0,3)
      .map(([name,count]) => name + ' (' + count + ')').join(', ') || '—';
    const values = [
      ['Distance travelled',withDistance ? number.format(distance) + ' km' : '—'],
      ['Unique destinations and stops',number.format(locations.size)],
      ['Average actual spend',withExpenses ? money.format(spending / withExpenses) : '—'],
      ['Most visited',mostCommon(locations)],
      ['Preferred categories',mostCommon(categories)],
      ['Estimated travel CO₂',withDistance ? number.format(carbon) + ' kg' : '—']
    ];
    metrics.hidden = !history.length;
    metrics.replaceChildren(...values.map(([label,value]) => {
      const card = node('div','','analytics-metric');
      card.append(node('span',label),node('strong',value));
      return card;
    }));
    const caption = node('p',history.length ?
      history.length + ' logged trips. Distance and CO₂ use planned road kilometres. CO₂ uses approximate per-vehicle factors; transit distance and emissions are excluded.' :
      'Log your first completed trip to see distance travelled, spending, favourite stops and estimated emissions.','note');
    log.replaceChildren(caption);
    if (!history.length) return;
    const details = node('details','','analytics-history');
    details.append(node('summary','Completed trips'));
    for (const trip of history) {
      const row = node('div','','analytics-row');
      const date = new Date(trip.logged).toLocaleDateString('en-IN',{dateStyle:'medium'});
      row.append(node('span',trip.route + ' · ' + date + (trip.actual === null ? '' : ' · ' + money.format(trip.actual))));
      const remove = node('button','Remove');
      remove.type = 'button';
      remove.setAttribute('aria-label','Remove ' + trip.route + ' from trip history');
      remove.addEventListener('click',() => saveHistory(history.filter(item => item.id !== trip.id),'Trip removed.'));
      row.append(remove);
      details.append(row);
    }
    log.append(details);
  }

  function saveHistory(trips,message) {
    try {
      localStorage.setItem(storageKey,JSON.stringify(trips));
      const wasOpen = log.querySelector('details')?.open;
      history = trips;
      renderDashboard();
      if (wasOpen && log.querySelector('details')) log.querySelector('details').open = true;
      complete.disabled = !active || history.some(trip => trip.id === active.id);
      analyticsStatus.textContent = message;
    } catch {
      analyticsStatus.textContent = 'Trip history could not be updated in this browser.';
    }
  }

  let departureKey;
  function setPlan(data,departure) {
    if (active?.data === data && departureKey === departure) return;
    departureKey = departure;
    pending?.abort();
    pending = null;
    active = data ? {data,id:JSON.stringify([data.travelMode,data.stops.map(stop => stop.point),departure?.toISOString()])} : null;
    const roadTrip = Boolean(data?.geometry?.coordinates?.length > 1);
    search.disabled = optimize.disabled = interest.disabled = visitTime.disabled = !roadTrip;
    complete.disabled = !active || history.some(trip => trip.id === active.id);
    cards.replaceChildren();
    status.textContent = data?.scheduled ? 'Suggested stops and route optimization are available for road itineraries.' :
      'Find stops close to the selected route or compare estimated drive times.';
  }

  function updatePreferences() {
    pending?.abort();
    pending = null;
    search.disabled = optimize.disabled = !active?.data.geometry;
    cards.replaceChildren();
    status.textContent = 'Select Find suggested stops to apply your preferences.';
    try {
      localStorage.setItem('raah.travel-preferences.v1',JSON.stringify({interest:interest.value,time:visitTime.value}));
    } catch { /* Preferences still apply to this session. */ }
  }
  interest.addEventListener('change',updatePreferences);
  visitTime.addEventListener('change',updatePreferences);

  async function run(message, task) {
    if (!active?.data.geometry || pending) return;
    const controller = new AbortController();
    pending = controller;
    search.disabled = optimize.disabled = true;
    status.textContent = message;
    try {
      await task(active.data,controller.signal);
    } catch (error) {
      if (!controller.signal.aborted) status.textContent = error.message;
    } finally {
      if (pending === controller) {
        pending = null;
        search.disabled = optimize.disabled = false;
      }
    }
  }

  search.addEventListener('click',() => run('Matching stops to your route and preferences…', async (data,signal) => {
    cards.replaceChildren();
    const coordinates = data.geometry.coordinates;
    const query = new URLSearchParams({
      points:JSON.stringify(nearbySamples(coordinates,data.stops,88,8)),
      stops:JSON.stringify(data.stops.map(stop => stop.point)),
      interest:interest.value,minutes:visitTime.value
    });
    const {places} = await requestJson('/api/recommendations?' + query,'Suggestions could not be loaded. Try again.',signal);
    if (signal.aborted) return;
    const list = places.map(place => {
      const card = node('article','','intelligence-card');
      const info = place.type + ' · ' + place.km + ' km from sampled route · ' + duration(place.visit);
      const actions = node('div','','smart-card-actions');
      const view = node('button','Show on map');
      const add = node('button','Add stop');
      view.type = add.type = 'button';
      view.addEventListener('click',() => showPlaceMarker(place));
      add.addEventListener('click',() => addNearbyStop(place,coordinates,status));
      actions.append(view,add);
      card.append(node('h4',place.name),node('p',info,'note'));
      if (place.description) card.append(node('p',place.description));
      card.append(actions);
      return card;
    });
    cards.replaceChildren(...list);
    status.textContent = list.length ? 'Distances are approximate. Adding a stop lets you recalculate the itinerary.' :
      'No catalogue stops match these preferences. Try a different interest or allow more visit time.';
  }));

  optimize.addEventListener('click',() => run('Comparing estimated travel times…',async (data,signal) => {
    if (data.stops.length < 4 || data.stops.some(stop => stop.routingOnly)) {
      const saved = await useFasterPath(data,signal);
      if (saved || !signal.aborted) status.textContent = saved ? 'Selected a route about ' + duration(saved) + ' faster.' :
        'No faster path was found for the same stops.';
      return;
    }
    const query = new URLSearchParams({
      points:JSON.stringify(data.stops.map(stop => stop.point)),travelMode:data.travelMode
    });
    const result = await requestJson('/api/optimize-stops?' + query,'Optimization could not be completed. Try again.',signal);
    if (signal.aborted) return;
    if (!result.savedMinutes) {
      status.textContent = 'The current stop order was fastest among the orders compared.';
      return;
    }
    setStops(result.order.map(index => data.stops[index]),result.savedMinutes);
  }));

  complete.addEventListener('click',() => {
    if (!active || history.some(trip => trip.id === active.id)) return;
    const {data,id} = active;
    const km = Number.isFinite(data.km) ? data.km : null;
    const route = data.stops[0].name + ' → ' + data.stops.at(-1).name;
    const places = data.stops.slice(1).filter((stop,index,array) => index === array.length - 1 || stop.visit > 0).map(stop => stop.name);
    const category = interest.value === 'all' ? null : interest.selectedOptions[0].textContent;
    saveHistory([{id,route,places,category,km,carbon:km === null ? null : km * emissions[data.travelMode],
      actual:actualSpend(),logged:new Date().toISOString()},...history],'Completed trip logged.');
  });
  renderDashboard();
  return {setPlan};
}
