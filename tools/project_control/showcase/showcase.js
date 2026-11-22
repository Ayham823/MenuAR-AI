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
const uploadHistory = document.getElementById('upload-history');
if (uploadHistory) {
  const status = document.getElementById('upload-history-status');
  fetch('/jobs').then(async response => {
    if (!response.ok) throw new Error('Could not load the private upload history.');
    const runs = await response.json();
    status.textContent = runs.length ? '' : 'Your uploads will appear here after you submit a photo.';
    for (const run of runs) {
      const card = document.createElement('article');
      const heading = document.createElement('h3');
      const prefix = '/jobs/' + encodeURIComponent(run.id);
      heading.textContent = run.name || 'Dish upload';
      card.append(heading);
      const meta = document.createElement('p');
      const label = {succeeded: 'Ready', queued: 'Queued', running: 'Generating', failed: 'Failed'};
      meta.textContent = [label[run.status] || run.status, run.created_at, run.id.slice(0, 8)].join(' · ');
      card.append(meta);

      if (run.has_image) {
        const figure = document.createElement('figure');
        const input = document.createElement('img');
        input.src = prefix + '/image';
        input.loading = 'lazy';
        input.alt = 'Input for ' + heading.textContent;
        const caption = document.createElement('figcaption');
        caption.textContent = run.has_original ? 'Original photo' : 'Saved processed input';
        figure.append(input, caption);
        card.append(figure);
      }
      if (run.has_model) {
        const details = document.createElement('details');
        const summary = document.createElement('summary');
        summary.textContent = run.provider === 'mock' ? 'Open test model' : 'Open 3D result';
        details.append(summary);
        const viewer = document.createElement('model-viewer');
        viewer.setAttribute('camera-controls', '');
        viewer.setAttribute('alt', '3D result for ' + heading.textContent);
        if (run.provider === 'triposr') viewer.setAttribute('orientation', '0deg -90deg 0deg');
        if (run.has_ar) {
          viewer.setAttribute('ar', '');
          viewer.setAttribute('ar-modes', 'quick-look');
          viewer.setAttribute('ios-src', prefix + '/ar');
        }
        details.addEventListener('toggle', () => {
          if (details.open && !viewer.hasAttribute('src')) {
            viewer.setAttribute('src', prefix + '/model');
            details.append(viewer);
          }
        });
        card.append(details);
      }
      if (run.has_ar) {
        const action = document.createElement('a');
        action.href = prefix + '/ar';
        action.download = 'model.usdz';
        action.textContent = 'Download USDZ for AR';
        card.append(action);
      }
      uploadHistory.append(card);
    }
  }).catch(error => { status.textContent = error.message; });
}
