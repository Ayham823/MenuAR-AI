for (const slider of document.querySelectorAll('.image-slider')) {
  const input = slider.querySelector('input');
  const overlap = slider.querySelector('.after');
  function update() {
    overlap.style.clipPath = `inset(0 ${100 - Number(input.value)}% 0 0)`;
  }
  input.addEventListener('input', update);
  update();
}

const comparison = document.querySelector('.camera-comparison');
if (comparison) {
  const viewers = [...comparison.querySelectorAll('model-viewer')];
  const enabled = document.getElementById('sync-cameras');
  for (const source of viewers) {
    source.addEventListener('camera-change', event => {
      if (!enabled.checked || event.detail.source !== 'user-interaction') return;
      const orbit = source.getCameraOrbit();
      const fieldOfView = source.getFieldOfView();
      for (const destination of viewers) {
        if (destination === source || !destination.loaded) continue;
        destination.cameraOrbit = `${orbit.theta}rad ${orbit.phi}rad ${orbit.radius}m`;
        destination.fieldOfView = `${fieldOfView}deg`;
        destination.jumpCameraToGoal();
      }
    });
  }
}

const deck = document.querySelector('.deck');
if (deck) {
  const includeDrafts = document.getElementById('include-drafts');
  const toggles = [...deck.querySelectorAll('input[data-slide]')];
  const empty = document.getElementById('deck-empty');
  function updateDeck() {
    let count = 0;
    for (const toggle of toggles) {
      const visible = includeDrafts.checked || toggle.dataset.reviewed === 'yes';
      toggle.closest('label').hidden = !visible;
      const slide = document.getElementById(toggle.dataset.slide);
      slide.hidden = !visible || !toggle.checked;
      if (!slide.hidden) count += 1;
    }
    empty.hidden = count !== 0;
    document.getElementById('print-deck').disabled = count === 0;
  }
  deck.addEventListener('change', updateDeck);
  document.getElementById('print-deck').addEventListener('click', () => window.print());
  updateDeck();
}
