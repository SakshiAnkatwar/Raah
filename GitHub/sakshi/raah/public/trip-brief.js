function createTripBrief(duration) {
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
  const foodInput = document.querySelector('#budget-food');
  const hotelInput = document.querySelector('#budget-hotel');
  const nightsInput = document.querySelector('#budget-nights');
  const actualInput = document.querySelector('#budget-actual');
  const amount = input => input.valueAsNumber || 0;
  const actualSpend = () => actualInput.value && actualInput.validity.valid ? amount(actualInput) : null;
  const peopleInput = document.querySelector('#budget-people');
  const totalInput = document.querySelector('#budget-total');
  const money = new Intl.NumberFormat('en-IN',{style:'currency',currency:'INR',minimumFractionDigits:0,maximumFractionDigits:2});
  const clock = new Intl.DateTimeFormat('en-IN',{dateStyle:'medium',timeStyle:'short'});
  let active;
  let fuelMode;
  let tripKey;
  const tollBox = document.querySelector('#toll-box');
  const tollLine = document.querySelector('#toll-line');
  let priorShape,priorMode;
  function updateTollLabel() {
    const entered=otherInput.value!=='' && otherInput.validity.valid;
    tollLine.textContent=entered?'Manual tolls · '+money.format(otherInput.valueAsNumber):'Tolls not included';
    document.querySelector('#edit-tolls').textContent=entered?'Edit tolls':'Enter tolls';
  }
  function setTolls(data) {
    tollBox.hidden=otherInput.parentElement.hidden=!['car','motorcycle'].includes(data.travelMode);
    if(data.geometry!==priorShape || data.travelMode!==priorMode) otherInput.value='';
    priorShape=data.geometry;
    priorMode=data.travelMode;
    updateTollLabel();
  }
  otherInput.addEventListener('input',updateTollLabel);
  document.querySelector('#edit-tolls').onclick=()=>{
    panel.open=true;
    otherInput.focus({preventScroll:true});
    otherInput.scrollIntoView({block:'center'});
  };


  function showBudget(data) {
    shares.hidden = true;
    shareList.replaceChildren();
    const motor = !fuelEstimate.hidden;
    const inputs = [totalInput,peopleInput,otherInput,foodInput,hotelInput,nightsInput,actualInput];
    if (motor) inputs.push(mileageInput,priceInput);
    if (inputs.some(input => !input.validity.valid) || !peopleInput.value) {
      budgetStatus.textContent = 'Check the amounts and traveller count.';
      return '';
    }
    const people = peopleInput.valueAsNumber;
    const fuelReady = motor && mileageInput.value && priceInput.value;
    const fuel = fuelReady ? data.km / amount(mileageInput) * amount(priceInput) : 0;
    const tolls = amount(otherInput);
    const food = amount(foodInput) * people;
    const hotel = amount(hotelInput) * amount(nightsInput);
    const hasEstimate = fuelReady || [otherInput,foodInput,hotelInput].some(input => input.value);
    const estimate = fuel + tolls + food + hotel;
    const budgetEntered = Boolean(totalInput.value);
    const total = budgetEntered ? amount(totalInput) : estimate;
    const paise = Math.round(total * 100);
    if (!Number.isSafeInteger(paise) || !Number.isSafeInteger(people) || !Number.isSafeInteger(Math.round(estimate * 100))) {
      budgetStatus.textContent = 'Enter smaller amounts and traveller count.';
      return '';
    }
    const linesForBudget = [];
    if(motor && otherInput.value==='') linesForBudget.push('Tolls not included');
    if (hasEstimate) {
      const costs = [
        fuelReady ? 'Fuel ' + money.format(fuel) : '',
        otherInput.value ? 'Tolls ' + money.format(tolls) : '',
        foodInput.value ? 'Food ' + money.format(food) : '',
        hotelInput.value ? 'Hotel ' + money.format(hotel) : ''
      ].filter(Boolean);
      const partial = (motor && (!otherInput.value || !fuelReady)) || (hotelInput.value && !amount(nightsInput)) || data.scheduled;
      linesForBudget.push(money.format(estimate) + (partial ? ' partial estimate' : ' estimated total') + ' · ' + costs.join(' · '));
    }
    if (budgetEntered && hasEstimate) linesForBudget.push(money.format(Math.abs(total-estimate)) + (estimate > total ? ' over budget' : ' left after listed costs'));
    if (budgetEntered) linesForBudget.push(money.format(total) + ' trip budget');
    const actual = actualSpend();
    if (actual !== null) {
      const reference = hasEstimate ? estimate : budgetEntered ? total : null;
      const gap = reference === null ? null : Math.round((actual - reference) * 100) / 100;
      const label = hasEstimate ? 'estimate' : 'budget';
      const comparison = gap === null ? '' : gap === 0 ? ' · Matches the ' + label :
        ' · ' + money.format(Math.abs(gap)) + (gap > 0 ? ' over the ' : ' under the ') + label;
      linesForBudget.push(money.format(actual) + ' actual spend' + comparison);
    }
    budgetStatus.textContent = linesForBudget.join('. ') || 'Enter expected costs or a total trip budget.';
    if (!hasEstimate && !budgetEntered) return linesForBudget.join('. ');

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
    if (budget) lines.push('',budget);
    text.value = lines.join('\n');
  }

  function setPlan(data,label,departure,deadline,links) {
    const nextKey = JSON.stringify([data.travelMode,data.stops[0].point,data.stops.at(-1).point]);
    if (tripKey && tripKey !== nextKey) for (const field of budgetFields) field.value=field.defaultValue;
    tripKey = nextKey;
    setTolls(data);
    active = {data,label,departure,deadline,links};
    const mode = data.travelMode;
    const motor = mode === 'car' || mode === 'motorcycle';
    fuelEstimate.hidden = !motor;
    if (motor && fuelMode && fuelMode !== mode) {
      mileageInput.value = '';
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
  const budgetFields=[totalInput,peopleInput,foodInput,hotelInput,nightsInput,actualInput,mileageInput,priceInput];
  function getBudget() {
    const saved=Object.fromEntries(budgetFields.map(input=>[input.id,input.value]));
    if(!tollBox.hidden && otherInput.value!=='') saved.manualToll=otherInput.value;
    return saved;
  }
  function restoreBudget(saved) {
    for(const input of budgetFields) input.value=saved[input.id]??input.defaultValue;
    if(saved.manualToll!==undefined && !otherInput.parentElement.hidden){

      otherInput.value=saved.manualToll;
      updateTollLabel();
    }
    render();
  }
  return {setPlan,actualSpend,getBudget,restoreBudget};
}
