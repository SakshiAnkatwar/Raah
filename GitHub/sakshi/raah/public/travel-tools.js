function createTravelTools({duration, requestJson, node}) {
  const panel = document.querySelector('#travel-intelligence');
  const metrics = panel.querySelector('.metrics');
  const weatherPanel = document.querySelector('#trip-weather');
  const weatherStatus = document.querySelector('#weather-status');
  const forecast = document.querySelector('#weather-forecast');
  const refresh = document.querySelector('#weather-refresh');
  const aiForm = document.querySelector('#travel-ai-form');
  const answer = document.querySelector('#travel-ai-answer');
  const aiStatus = document.querySelector('#travel-ai-status');
  let active;
  let weatherRequest;
  let weatherLoaded = false;
  let aiRequest;

  function updateMetrics() {
    if (!active) return;
    const {data, alternatives, budget} = active;
    const visits = data.stops.filter(stop => !stop.routingOnly).reduce((sum, stop) => sum + (stop.visit ?? 0), 0);
    const rows = [
      [data.scheduled ? 'Check operator' : data.km + ' km', 'Route distance'],
      [data.scheduled ? 'Check operator' : duration(data.drive), 'Travel time'],
      [duration(visits), 'Time at stops'],
      [data.scheduled ? '—' : String(alternatives), 'Alternate paths found'],
      [budget || 'Add a budget', 'Estimated cost per traveller'],
    ];
    metrics.replaceChildren(...rows.map(([value,label]) => {
      const card = node('div','','metric');
      card.append(node('b',value),node('span',label));
      return card;
    }));
  }

  function describeWeather(code) {
    if (code === 0) return 'Clear';
    if (code <= 3) return 'Cloudy';
    if (code <= 48) return 'Fog';
    if (code >= 95) return 'Thunderstorms';
    if ((code >= 71 && code <= 77) || code >= 85) return 'Snow';
    return 'Rain or drizzle';
  }

  async function loadWeather(force = false) {
    if (!active || weatherRequest || (weatherLoaded && !force)) return;
    const {name,point} = active.data.stops.at(-1);
    if (!point) {
      weatherStatus.textContent = 'Weather needs a mapped destination.';
      return;
    }
    const request = new AbortController();
    weatherRequest = request;
    refresh.disabled = true;
    weatherStatus.textContent = 'Loading weather for ' + name + '…';
    try {
      const {current,daily,timezone} = await requestJson('/api/weather?' +
        new URLSearchParams({point:JSON.stringify(point)}), 'Weather is temporarily unavailable.', request.signal);
      if (weatherRequest !== request) return;
      weatherStatus.textContent = name + ' · ' + current.temperature_2m + ' °C · ' +
        describeWeather(current.weather_code) + ' · Wind ' + current.wind_speed_10m + ' km/h · Updated ' +
        current.time.replace('T',' ') + ' (' + timezone + ')';
      forecast.replaceChildren(...daily.time.map((date,i) => {
        const rain = daily.precipitation_probability_max[i];
        return node('li',date + ' · ' + daily.temperature_2m_min[i] + '–' +
          daily.temperature_2m_max[i] + ' °C · ' + (rain == null ? 'Rain forecast unavailable' : rain + '% rain chance'));
      }));
      weatherLoaded = true;
    } catch (error) {
      if (weatherRequest === request) {
        forecast.replaceChildren();
        weatherStatus.textContent = error.message;
        weatherLoaded = false;
      }
    } finally {
      if (weatherRequest === request) {
        weatherRequest = undefined;
        refresh.disabled = false;
      }
    }
  }

  weatherPanel.addEventListener('toggle',() => {
    if (weatherPanel.open) loadWeather();
  });
  refresh.addEventListener('click',() => loadWeather(true));

  aiForm.addEventListener('submit', async event => {
    event.preventDefault();
    if (!active || aiRequest) return;
    const kind = event.submitter?.value ?? 'assistant';
    const prompt = aiForm.elements.prompt.value.trim();
    if (kind === 'assistant' && !prompt) {
      aiStatus.textContent = 'Enter a travel question.';
      aiForm.elements.prompt.focus();
      return;
    }
    const {data,budget} = active;
    const context = [
      data.stops.filter(stop => !stop.routingOnly).map(stop => stop.name).join(' → '),
      'Mode: ' + data.travelMode,
      data.scheduled ? 'Check operator schedules.' : data.km + ' km · ' + duration(data.drive),
      budget ? 'Estimated per person: ' + budget : '',
    ].filter(Boolean).join('\n').slice(0,3500);
    const request = new AbortController();
    aiRequest = request;
    aiForm.querySelectorAll('button').forEach(button => button.disabled = true);
    answer.hidden = true;
    aiStatus.textContent = 'Preparing your trip advice…';
    try {
      const response = await fetch('/api/travel-ai',{
        method:'POST', headers:{'Content-Type':'application/json'},
        signal:AbortSignal.any([request.signal,AbortSignal.timeout(30_000)]),
        body:JSON.stringify({kind,context,prompt,days:aiForm.elements.days.valueAsNumber}),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || 'AI is temporarily unavailable.');
      if (aiRequest !== request) return;
      answer.textContent = data.answer;
      answer.hidden = false;
      aiStatus.textContent = 'AI-generated suggestions. Check bookings, opening hours and road conditions.';
    } catch (error) {
      if (aiRequest === request) aiStatus.textContent = error.name === 'TimeoutError' ?
        'AI took too long. Please retry.' : error instanceof SyntaxError ?
          'AI is temporarily unavailable. Please retry.' : error.message;
    } finally {
      if (aiRequest === request) {
        aiRequest = undefined;
        aiForm.querySelectorAll('button').forEach(button => button.disabled = false);
      }
    }
  });

  return {
    setPlan(data, alternatives) {
      const locationChanged = String(active?.data.stops.at(-1)?.point) !== String(data.stops.at(-1).point);
      if (locationChanged) {
        weatherRequest?.abort();
        weatherRequest = undefined;
        weatherLoaded = false;
        forecast.replaceChildren();
        weatherStatus.textContent = '';
        refresh.disabled = false;
      }
      if (active?.data !== data) {
        aiRequest?.abort();
        aiRequest = undefined;
        aiForm.querySelectorAll('button').forEach(button => button.disabled = false);
        answer.hidden = true;
        aiStatus.textContent = '';
      }
      active = {data, alternatives, budget:''};
      updateMetrics();
      if (weatherPanel.open) loadWeather();
    },
    setBudget(budget) {
      if (!active) return;
      active.budget = budget;
      updateMetrics();
    },
  };
}
