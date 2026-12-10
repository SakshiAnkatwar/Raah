function createTripBrief(duration, onBudget) {
  const panel = document.querySelector('#trip-brief');
  const budgetPanel = document.querySelector('#brief-budget');
  const fuelEstimate = document.querySelector('#fuel-estimate');
  const budgetStatus = document.querySelector('#budget-result');
  const shares = document.querySelector('#budget-shares');
  const shareList = document.querySelector('#budget-share-list');
  const text = document.querySelector('#brief-text');
  const status = document.querySelector('#brief-status');
  const mileageInput = document.querySelector('#budget-mileage');
  const priceInput = document.querySelector('#budget-price');
  const otherInput = document.querySelector('#budget-other');
  const journeyInput = document.querySelector('#budget-journey');
  const expenses = ['budget-stay','budget-meals','budget-buffer'].map(id => document.getElementById(id));
  const [stayInput, mealsInput, bufferInput] = expenses;
  const peopleInput = document.querySelector('#budget-people');
  const totalInput = document.querySelector('#budget-total');
  const money = new Intl.NumberFormat('en-IN',{style:'currency',currency:'INR',minimumFractionDigits:0,maximumFractionDigits:2});
  const clock = new Intl.DateTimeFormat('en-IN',{dateStyle:'medium',timeStyle:'short'});
  let active;
  let fuelMode;

  function showBudget(data) {
    shares.hidden = true;
    shareList.replaceChildren();
    if (!totalInput.validity.valid || !peopleInput.validity.valid || !peopleInput.value) {
      budgetStatus.textContent = 'Enter a valid budget and number of travellers.';
      return '';
    }
    const budgetEntered = Boolean(totalInput.value);
    const fuelAvailable = !fuelEstimate.hidden;
    const fuelRequested = fuelAvailable && Boolean(mileageInput.value || priceInput.value);
    const extras = [...expenses, ...(fuelAvailable ? [otherInput] : [])];
    if (extras.some(input => !input.validity.valid) ||
        (fuelRequested && [mileageInput,priceInput].some(input => !input.value || !input.validity.valid))) {
      budgetStatus.textContent = 'Enter valid costs, mileage and fuel price.';
      return '';
    }
    const cost = input => input.valueAsNumber || 0;
    const litres = fuelRequested ? data.km * Number(journeyInput.value) / mileageInput.valueAsNumber : 0;
    const fuel = litres * cost(priceInput);
    const estimates = fuel + (fuelAvailable ? cost(otherInput) : 0) + cost(stayInput) + cost(mealsInput);
    const contingency = estimates * cost(bufferInput) / 100;
    const hasEstimate = fuelRequested || extras.some(input => input !== bufferInput && input.value !== '');
    if (!budgetEntered && !hasEstimate) {
      budgetStatus.textContent = 'Enter a total budget or add trip expenses to calculate an estimate.';
      return '';
    }
    const estimate = estimates + contingency;
    const total = hasEstimate ? estimate : cost(totalInput);
    const details = [];
    if (fuelRequested) details.push(litres.toFixed(1) + ' L fuel · ' + money.format(fuel));
    if (contingency) details.push(money.format(contingency) + ' contingency');
    if (hasEstimate && budgetEntered) {
      const gap = cost(totalInput) - estimate;
      details.push(money.format(Math.abs(gap)) + (gap >= 0 ? ' under budget' : ' over budget'));
    }
    const people = peopleInput.valueAsNumber;
    const paise = Math.round(total * 100);
    if (!Number.isSafeInteger(paise) || !Number.isSafeInteger(people)) {
      budgetStatus.textContent = 'Enter a smaller budget and traveller count.';
      return '';
    }
    details.unshift(money.format(paise / 100) + (hasEstimate ? ' estimated total' : ' total budget'));
    budgetStatus.textContent = details.join(' · ');
    onBudget(money.format(paise / (100 * people)));

    const base = Math.floor(paise / people);
    const remainder = paise % people;
    const lines = [];
    function addShare(first, last, amount) {
      if (first > last) return;
      const label = first === last ? 'Member ' + first : 'Members ' + first + '–' + last;
      const value = money.format(amount / 100) + (first === last ? '' : ' each');
      const term = document.createElement('dt');
      const contribution = document.createElement('dd');
      term.textContent = label;
      contribution.textContent = value;
      shareList.append(term,contribution);
      lines.push(label + ': ' + value);
    }
    if (people <= 20) {
      for (let member = 1; member <= people; member++) {
        addShare(member,member,base + (member <= remainder ? 1 : 0));
      }
    } else {
      addShare(1,remainder,base + 1);
      addShare(remainder + 1,people,base);
    }
    shares.hidden = false;
    return budgetStatus.textContent + '\nMember contributions:\n' + lines.join('\n');
  }

  function render() {
    if (!active) return;
    const {data,label,departure,deadline,links} = active;
    const {stops} = data;
    const lines = ['Raah trip brief', stops[0].name + ' → ' + stops.at(-1).name, 'Travel mode: ' + label];
    if (data.corridor) lines.push('Selected path: ' + data.corridor);
    if (data.scheduled) {
      lines.push('', 'Check operator schedules and ticket availability before departure.');
      stops.slice(1).forEach((stop,index) => {
        lines.push((index + 1) + '. ' + stops[index].name + ' → ' + stop.name);
        if (links[index]) lines.push(links[index]);
        if (stop.visit) lines.push('Planned visit: ' + duration(stop.visit));
      });
    } else {
      lines.push('Distance: ' + data.km + ' km · Travel time: ' + duration(data.drive));
      if (deadline) lines.push('Arrival target: ' + clock.format(deadline));
      lines.push('');
      let minutes = 0;
      stops.forEach((stop,index) => {
        minutes += stop.minutes ?? 0;
        const arrival = new Date(departure.getTime() + minutes * 60_000);
        const timing = index ? ' — ' + stop.km + ' km from previous stop' : ' — Departure';
        const visit = stop.visit ? ' · ' + duration(stop.visit) + ' visit' : '';
        lines.push(clock.format(arrival) + ' · ' + stop.name + timing + visit);
        minutes += stop.visit;
      });
      if (links[0]) lines.push('', 'Google Maps: ' + links[0]);
      lines.push('', 'Trip times are estimates.');
    }
    const budget = showBudget(data);
    if (!budget) onBudget('');
    if (budget) lines.push('',budget);
    text.value = lines.join('\n');
  }

  function setPlan(data,label,departure,deadline,links) {
    active = {data,label,departure,deadline,links};
    const mode = data.travelMode;
    const motor = mode === 'car' || mode === 'motorcycle';
    fuelEstimate.hidden = !motor;
    if (motor && fuelMode && fuelMode !== mode) {
      mileageInput.value = '';
      otherInput.value = '';
    }
    if (motor) fuelMode = mode;
    status.textContent = '';
    render();
  }

  budgetPanel.addEventListener('input',render);
  document.querySelector('#open-brief').addEventListener('click',() => {
    panel.open = true;
    panel.querySelector('summary').focus();
    panel.scrollIntoView({block:'start'});
  });
  document.querySelector('#copy-brief').addEventListener('click',async () => {
    try {
      await navigator.clipboard.writeText(text.value);
      status.textContent = 'Itinerary copied.';
    } catch {
      text.focus();
      text.select();
      status.textContent = 'The itinerary is selected. Copy it using your browser or keyboard.';
    }
  });
  document.querySelector('#download-brief').addEventListener('click',() => {
    const url = URL.createObjectURL(new Blob([text.value],{type:'text/plain;charset=utf-8'}));
    const link = document.createElement('a');
    link.href = url;
    link.download = 'raah-trip.txt';
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url),1000);
    status.textContent = 'Itinerary download started.';
  });
  return {setPlan};
}
