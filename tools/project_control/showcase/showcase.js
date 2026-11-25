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
const uploadComparison = document.getElementById('upload-comparison');
if (uploadHistory || uploadComparison) {
  const status = document.getElementById('upload-history-status');
  const selectors = {
    triposr: document.getElementById('compare-triposr'),
    preprocessing: document.getElementById('compare-preprocessing'),
    segmentation: document.getElementById('compare-segmentation'),
    reviewed: document.getElementById('compare-reviewed'),
  };
  function setupViewer(run, prefix) {
    const viewer = document.createElement('model-viewer');
    viewer.setAttribute('camera-controls', '');
    viewer.setAttribute('alt', '3D result for ' + (run.name || 'Dish upload'));
    if (run.provider === 'triposr') viewer.setAttribute('orientation', '0deg -90deg 0deg');
    if (run.has_ar) {
      viewer.setAttribute('ar', '');
      viewer.setAttribute('ar-modes', 'quick-look');
      viewer.setAttribute('ios-src', prefix + '/ar');
    }
    return viewer;
  }
  function openInAR(url, thumbnail) {
    const launch = document.createElement('a');
    launch.href = url;
    launch.rel = 'ar';
    launch.className = 'native-ar';
    launch.setAttribute('aria-label', 'Open in AR');
    const image = document.createElement('img');
    image.alt = '';
    image.src = thumbnail;
    launch.append(image);
    return launch;
  }
  fetch('/jobs').then(async response => {
    if (!response.ok) throw new Error('Could not load the private upload history.');
    const runs = await response.json();
    if (uploadComparison) {
      for (const run of runs.filter(run => run.has_model && run.provider !== 'mock')) {
        const select = selectors[run.reviewed_plate ? 'reviewed' : run.generation_level];
        if (!select) continue;
        const option = document.createElement('option');
        option.value = run.id;
        option.textContent = (run.name || 'Dish upload') + ' · ' + run.created_at;
        select.append(option);
      }
      status.textContent = 'Choose one generated model from each level.';
      for (const select of Object.values(selectors)) {
      select.addEventListener('change', () => {
        uploadComparison.replaceChildren();
        for (const input of Object.values(selectors)) {
          const run = runs.find(item => item.id === input.value && item.has_model);
          if (!run) continue;
          const panel = document.createElement('section');
          const title = document.createElement('h3');
          title.textContent = input.closest('label').firstChild.textContent.trim();
          const prefix = '/jobs/' + encodeURIComponent(run.id);
          const viewer = setupViewer(run, prefix);
          viewer.setAttribute('src', prefix + '/model');
          panel.append(title, viewer);
          if (run.has_ar) panel.append(openInAR(prefix + '/ar', prefix + '/image'));
          uploadComparison.append(panel);
        }
      });
      }
      return;
    }
    status.textContent = runs.length ? '' : 'Your uploads will appear here after you submit a photo.';
    for (const run of runs) {
      const pilotLabels = {
        'segmentation-pilot': 'Center-seeded mask',
        'segmentation-u2netp': 'U²-Net · automatic food mask',
        'segmentation-reviewed-plate': 'U²-Net · manually outlined plate',
      };
      for (const variant of run.segmentation_pilots || (run.has_segmentation_pilot ? ['segmentation-pilot'] : [])) {
        const list = document.getElementById('segmentation-history');
        list.querySelector(':scope > p')?.remove();
        const entry = document.createElement('article');
        const title = document.createElement('h3');
        title.textContent = (run.name || 'Dish upload') + ' · ' + pilotLabels[variant];
        const base = '/jobs/' + encodeURIComponent(run.id) + '/' + encodeURIComponent(variant) + '/';
        const preview = document.createElement('img');
        preview.src = base + 'mask-review.jpg';
        preview.alt = 'Saved input, predicted mask and retained foreground';
        entry.append(title, preview);
        for (const level of ['level-2', 'level-3']) {
          const details = document.createElement('details');
          const summary = document.createElement('summary');
          summary.textContent = level + ' · View 3D and AR';
          const viewer = setupViewer(run, base);
          viewer.setAttribute('ar', '');
          viewer.setAttribute('ar-modes', 'quick-look');
          viewer.setAttribute('ios-src', base + level + '.usdz');
          details.addEventListener('toggle', () => {
            if (details.open) viewer.setAttribute('src', base + level + '.glb');
          });
          details.append(summary, viewer);
          details.append(openInAR(base + level + '.usdz', base + 'mask-review.jpg'));
          entry.append(details);
        }
        const report = document.createElement('a');
        report.href = base + 'comparison.json';
        report.textContent = 'Run settings and measurements';
        entry.append(report);
        list.append(entry);
      }
      const card = document.createElement('article');
      const heading = document.createElement('h3');
      const prefix = '/jobs/' + encodeURIComponent(run.id);
      heading.textContent = run.name || 'Dish upload';
      card.append(heading);
      const meta = document.createElement('p');
      const label = {succeeded: 'Ready', queued: 'Queued', running: 'Generating', failed: 'Failed'};
      const method = run.generation_level === 'segmentation' ? (run.reviewed_plate ? 'Reviewed plate' : 'Automatic mask') : '';
      meta.textContent = [label[run.status] || run.status, method, run.created_at].filter(Boolean).join(' · ');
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
        if (!run.has_original) {
          const rotate = document.createElement('button');
          rotate.type = 'button';
          rotate.textContent = 'Rotate preview';
          let quarterTurns = 0;
          rotate.addEventListener('click', () => {
            quarterTurns = (quarterTurns + 1) % 4;
            input.style.rotate = (quarterTurns * 90) + 'deg';
          });
          figure.append(rotate);
        }
        card.append(figure);
      }
      if (run.has_preprocessed) {
        const figure = document.createElement('figure');
        const input = document.createElement('img');
        input.src = prefix + '/preprocessed';
        input.loading = 'lazy';
        input.alt = 'Preprocessed input for ' + heading.textContent;
        const caption = document.createElement('figcaption');
        caption.textContent = 'Preprocessed input';
        figure.append(input, caption);
        card.append(figure);
      }
      if (run.has_model) {
        const details = document.createElement('details');
        const summary = document.createElement('summary');
        summary.textContent = run.provider === 'mock' ? 'Open test model' : 'Open 3D result';
        details.append(summary);
        const viewer = setupViewer(run, prefix);
        details.addEventListener('toggle', () => {
          if (details.open && !viewer.hasAttribute('src')) {
            viewer.setAttribute('src', prefix + '/model');
            details.append(viewer);
          }
        });
        card.append(details);
      }
      if (run.has_ar) {
        card.append(openInAR(prefix + '/ar', prefix + '/image'));
        const action = document.createElement('a');
        action.href = prefix + '/ar';
        action.download = 'model.usdz';
        action.textContent = 'Download USDZ for AR';
        card.append(action);
      }
      if (run.review_url) {
        const action = document.createElement('a');
        action.href = run.review_url;
        action.textContent = 'Open review and publishing';
        card.append(action);
      }
      if (run.has_mesh_density) {
        const base = prefix + '/mesh-density/';
        const details = document.createElement('details');
        const summary = document.createElement('summary');
        summary.textContent = 'Mesh detail comparison';
        const views = document.createElement('img');
        views.loading = 'lazy';
        views.src = base + 'views.png';
        views.alt = 'Resolution 48 and 96 in front, side and top views';
        const viewer = setupViewer(run, prefix);
        const measures = document.createElement('p');
        viewer.setAttribute('ios-src', base + 'model.usdz');
        details.addEventListener('toggle', async () => {
          if (!details.open || viewer.hasAttribute('src')) return;
          viewer.setAttribute('src', base + 'model.glb');
          try {
            const response = await fetch(base + 'comparison.json');
            if (!response.ok) throw Error();
            const data = await response.json();
            measures.textContent = data.runs.map(r =>
              r.resolution + '³: ' + r.faces.toLocaleString() + ' triangles, ' +
              (r.glb_bytes / 1024).toFixed(0) + ' KiB'
            ).join(' · ');
          } catch {
            measures.textContent = 'Measurements could not be loaded.';
          }
        });
        const report = document.createElement('a');
        report.href = base + 'comparison.json';
        report.textContent = 'Mesh counts, sizes and timings';
        details.append(summary, views, measures, viewer, openInAR(base + 'model.usdz', prefix + '/image'), report);
        card.append(details);
      }
      const info = document.createElement('details');
      const summary = document.createElement('summary');
      summary.textContent = 'Run details';
      const id = document.createElement('code');
      id.textContent = run.id;
      info.append(summary, id);
      card.append(info);
      const sections = {preprocessing: 'preprocessing-history', segmentation: 'segmentation-generations'};
      const target = document.getElementById(sections[run.generation_level]) || uploadHistory;
      target.append(card);
    }
  }).catch(error => { status.textContent = error.message; });
}
