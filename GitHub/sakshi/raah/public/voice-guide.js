function createVoiceGuide() {
  const panel = document.querySelector('#voice-guide');
  const compare = document.querySelector('#read-routes');
  const start = document.querySelector('#start-guide');
  const test = document.querySelector('#test-voice');
  const repeat = document.querySelector('#repeat-guide');
  const stop = document.querySelector('#stop-guide');
  const status = document.querySelector('#voice-status');
  const fullPage = document.querySelector('#voice-full-page');
  const audioStatus = document.querySelector('#voice-audio-status');
  const nativeSpeech = Boolean(window.speechSynthesis && window.SpeechSynthesisUtterance);
  const AudioEngine = window.AudioContext || window.webkitAudioContext;
  const canSpeak = Boolean(nativeSpeech || AudioEngine);
  let route;
  let options = [];
  let loading = false;
  let session;
  let audioContext;
  let playback;

  function stopAudio() {
    const current = playback;
    playback = undefined;
    if (current) {
      clearTimeout(current.timer);
      current.request.abort();
      current.source?.stop();
    }
    if (nativeSpeech) window.speechSynthesis.cancel();
  }

  function speak(message, confirm = false) {
    if (!canSpeak) return;
    stopAudio();
    audioStatus.textContent = '';
    const current = {request:new AbortController()};
    playback = current;
    let audioReady;
    if (AudioEngine) {
      try {
        audioContext ??= new AudioEngine();
        audioReady = audioContext.resume().then(() => true, () => false);
      } catch {
        audioReady = undefined;
      }
    }

    const started = () => {
      if (playback !== current) return;
      clearTimeout(current.timer);
      if (confirm) audioStatus.textContent = 'Test message playing. If you cannot hear it, check your media volume or audio output.';
    };
    const fallback = async () => {
      if (playback !== current || current.fallback) return;
      current.fallback = true;
      clearTimeout(current.timer);
      if (nativeSpeech) window.speechSynthesis.cancel();
      try {
        if (!audioReady) throw new Error();
        const response = await fetch('/api/voice',{
          method:'POST',headers:{'Content-Type':'application/json'},
          body:JSON.stringify({text:message.slice(0,650)}),signal:current.request.signal
        });
        if (!response.ok) throw new Error();
        const buffer = await audioContext.decodeAudioData(await response.arrayBuffer());
        if (!(await audioReady)) throw new Error();
        if (playback !== current) return;
        const source = audioContext.createBufferSource();
        current.source = source;
        source.buffer = buffer;
        source.connect(audioContext.destination);
        source.onended = () => {if (current.source === source) current.source = undefined;};
        source.start();
        started();
      } catch {
        if (playback === current) audioStatus.textContent = 'Audio could not play. Tap Test voice again or use voice navigation in Google Maps.';
      }
    };
    const voices = nativeSpeech ? window.speechSynthesis.getVoices() : [];
    if (!voices.length) {
      fallback();
      return;
    }
    const voice = voices.find(item => /^en[-_]IN$/i.test(item.lang)) ??
      voices.find(item => /^en(?:[-_]|$)/i.test(item.lang));
    if (!voice) {
      fallback();
      return;
    }
    const phrase = new SpeechSynthesisUtterance(message);
    phrase.voice = voice;
    phrase.lang = voice.lang;
    phrase.rate = .95;
    phrase.onstart = started;
    phrase.onerror = fallback;
    current.timer = setTimeout(fallback,1800);
    try {
      window.speechSynthesis.speak(phrase);
    } catch {
      fallback();
    }
  }

  function refresh() {
    panel.hidden = !route;
    compare.disabled = !canSpeak || !options.length || Boolean(session);
    test.disabled = !canSpeak || Boolean(session);
    start.disabled = !canSpeak || !navigator.geolocation || !route?.directions?.length;
    start.hidden = Boolean(session);
    repeat.hidden = stop.hidden = !session;
    repeat.disabled = !session?.message;
  }

  function end(message, cancelSpeech = true) {
    if (session?.watch !== undefined) navigator.geolocation.clearWatch(session.watch);
    session = undefined;
    if (cancelSpeech && canSpeak) stopAudio();
    status.textContent = message;
    refresh();
  }

  function setRoute(next) {
    if (route?.geometry === next?.geometry) return;
    route = next;
    fullPage.hidden = true;
    const available = next?.directions?.length && navigator.geolocation;
    end(canSpeak && available ? 'Start before you leave and keep Raah open for GPS prompts.' :
      'GPS voice guidance is unavailable here. Open Google Maps for navigation.');
  }

  function setPaths(original, alternatives, selected, pending) {
    options = original ? [original, ...alternatives] : [];
    options = options.map((path,index) => ({
      km: path.km, minutes: path.drive ?? path.legs.reduce((sum,leg) => sum + leg.minutes,0),
      name: path.label || path.corridor || (index ? 'Path ' + (index + 1) : 'Original path'), selected: index === selected + 1
    }));
    loading = pending;
    refresh();
  }

  const distanceText = metres => metres >= 1000 ?
    (metres / 1000).toFixed(1) + ' kilometres' : Math.max(10, Math.round(metres / 10) * 10) + ' metres';

  compare.addEventListener('click', () => {
    const message = options.map(option =>
      option.name + (option.selected ? ', selected' : '') + '. ' +
      option.km + ' kilometres, about ' + option.minutes + ' minutes of travel.'
    ).join(' ');
    if (message) speak(message + (loading ? ' Alternate paths are still loading.' : ''));
  });
  test.addEventListener('click', () => speak('Raah voice guide is ready.',true));

  function trackGeometry(geometry) {
    const parts = geometry.type === 'MultiLineString' ? geometry.coordinates : [geometry.coordinates];
    const origin = parts[0][0];
    const horizontal = 111195 * Math.cos(origin[1] * Math.PI / 180);
    const point = (lon,lat) => [(lon - origin[0]) * horizontal,(lat - origin[1]) * 111195];
    const segments = [];
    let length = 0;
    for (const part of parts) {
      for (let i = 1; i < part.length; i++) {
        const [x,y] = point(...part[i - 1]);
        const [x2,y2] = point(...part[i]);
        const dx = x2 - x, dy = y2 - y;
        const span = Math.hypot(dx,dy);
        if (span <= .01) continue;
        segments.push({x,y,dx,dy,span,offset:length});
        length += span;
      }
    }
    return {point,segments,length};
  }

  function locate(track,coords,previous,timestamp) {
    const [x,y] = track.point(coords.longitude,coords.latitude);
    const reach = previous ? Math.max(300,(timestamp - previous.time) / 1000 * 65) : Infinity;
    let match;
    for (const s of track.segments) {
      if (previous && (s.offset + s.span < previous.offset - 65 || s.offset > previous.offset + reach)) continue;
      const fraction = Math.max(0, Math.min(1, ((x - s.x) * s.dx + (y - s.y) * s.dy) / (s.span * s.span)));
      const gap = Math.hypot(x - s.x - s.dx * fraction,y - s.y - s.dy * fraction);
      if (!match || gap < match.gap - 4) match = {gap,offset:s.offset + fraction * s.span,time:timestamp};
    }
    return match;
  }

  function showPrompt(current,message,announce = false) {
    if (current.message !== message) {
      current.message = message;
      status.textContent = message;
    }
    if (announce) speak(message);
    refresh();
  }

  function locationUpdate(current,position) {
    if (session !== current) return;
    const {coords,timestamp} = position;
    if (coords.accuracy > 65) {
      showPrompt(current,'Waiting for a stronger GPS signal.');
      return;
    }
    const fix = locate(current.track,coords,current.fix,timestamp);
    if (!fix || fix.gap > Math.max(45,coords.accuracy * 1.5)) {
      if (!current.offRoute) {
        current.offRoute = true;
        showPrompt(current,'You appear to be off the selected route. Use Google Maps for rerouting.',true);
      }
      return;
    }
    current.offRoute = false;
    current.fix = fix;
    const travelled = fix.offset / current.track.length * current.length;
    const remainingTrip = current.length - travelled;
    if (remainingTrip <= 25) {
      const message = 'You have reached your destination.';
      speak(message);
      end(message,false);
      return;
    }
    const index = current.steps.findIndex(step => step.meters >= travelled - 15);
    if (index < 0) return;
    const step = current.steps[index];
    const remaining = step.meters - travelled;
    const instruction = step.kind === 'arrive' ? 'Arrive at ' + route.stops[step.leg + 1].name : step.text;
    const message = remaining <= 25 ? instruction : 'In ' + distanceText(remaining) + ', ' + instruction;
    const defaultLead = route.travelMode === 'car' || route.travelMode === 'motorcycle' ? 150 : 60;
    const lead = coords.speed === null ? defaultLead : Math.max(60,Math.min(350,coords.speed * 14));
    const announce = remaining <= lead && index > current.spoken;
    if (announce) current.spoken = index;
    showPrompt(current,message,announce);
  }

  start.addEventListener('click', () => {
    fullPage.hidden = true;
    const policy = document.permissionsPolicy || document.featurePolicy;
    if (policy?.allowsFeature?.('geolocation') === false) {
      status.textContent = 'This embedded preview blocks location access. Open Raah as a full page and try again.';
      if (window.self !== window.top) fullPage.hidden = false;
      return;
    }
    const track = trackGeometry(route.geometry);
    const steps = route.directions.filter(step => step.kind !== 'depart');
    const length = steps.at(-1)?.meters;
    if (!length || !track.length) {
      status.textContent = 'Turn instructions are unavailable. Open Google Maps for guidance.';
      return;
    }
    const current = {track,steps,length,spoken:-1};
    session = current;
    showPrompt(current,'Voice guidance started. Waiting for your location.',true);
    try {
      current.watch = navigator.geolocation.watchPosition(
        position => locationUpdate(current,position),
        error => {
          if (session !== current) return;
          if (error.code === 1) {
            end('Location permission is blocked. In your browser’s site settings, allow Location for Raah, then tap Start voice guidance again.');
            if (window.self !== window.top) fullPage.hidden = false;
          } else if (error.code === 2) {
            showPrompt(current,'Your device could not send a location. Turn on device Location Services and keep this tab open.');
          } else {
            showPrompt(current,'Still waiting for a GPS fix. Keep Raah open and move to an area with a clearer signal.');
          }
        },
        {enableHighAccuracy:true,maximumAge:3000,timeout:18000}
      );
    } catch {
      end('This browser could not start location tracking. Open Raah as a full page or use Google Maps for guidance.');
      if (window.self !== window.top) fullPage.hidden = false;
    }
  });
  repeat.addEventListener('click', () => {
    if (session?.message) speak(session.message);
  });
  stop.addEventListener('click', () => end('Voice guidance stopped.'));
  window.addEventListener('pagehide',() => end('Voice guidance stopped.'));
  refresh();
  return {setRoute,setPaths};
}
