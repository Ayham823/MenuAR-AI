for (const slider of document.querySelectorAll('.image-slider')) {
  const input = slider.querySelector('input');
  const overlap = slider.querySelector('.after');
  function update() {
    overlap.style.clipPath = `inset(0 ${100 - Number(input.value)}% 0 0)`;
  }
  input.addEventListener('input', update);
  update();
}

function linkCameras(comparison, enabled) {
  const viewers = comparison.querySelectorAll('model-viewer');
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
const comparison = document.querySelector('.camera-comparison');
if (comparison) linkCameras(comparison, document.getElementById('sync-cameras'));

const latest = document.getElementById('latest-generation');
if (latest) {
  fetch('/ai/latest/status').then(response => {
    if (!response.ok) throw Error();
    return response.json();
  }).then(level => {
    latest.textContent = 'Latest verified generation · Level ' + level.number + ' — ' + level.name;
  }).catch(() => { latest.textContent = 'Generation availability could not be checked.'; });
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
  const historyLevel = uploadHistory?.dataset.level;
  const requestedRun = historyLevel && new URLSearchParams(location.search).get('run');
  function segmentationMethod(run) {
    const targets = {food_only: 'Food only', food_and_plate: 'Food and plate', complete_meal: 'Complete meal'};
    return run.generation_level === 'segmentation'
      ? (targets[run.segmentation_target] || (run.reviewed_plate ? 'Reviewed plate' : 'Automatic mask')) : '';
  }
  function runLabel(run) {
    return [run.level_number && 'L' + run.level_number, run.name || 'Dish upload', segmentationMethod(run), run.created_at]
      .filter(Boolean).join(' · ');
  }
  function setupViewer(run, prefix) {
    const viewer = document.createElement('model-viewer');
    viewer.setAttribute('camera-controls', '');
    viewer.setAttribute('disable-pan', '');
    viewer.setAttribute('camera-orbit', '180deg 75deg auto');
    viewer.setAttribute('shadow-intensity', '0.8');
    viewer.setAttribute('shadow-softness', '0.8');
    viewer.setAttribute('ar', '');
    viewer.setAttribute('ar-modes', 'webxr');
    viewer.setAttribute('alt', '3D result for ' + (run.name || 'Dish upload'));
    if (run.provider === 'triposr') viewer.setAttribute('orientation', '0deg -90deg 0deg');
    if (run.has_ar) {
      viewer.setAttribute('ar-modes', 'webxr quick-look');
      viewer.setAttribute('ios-src', prefix + '/ar');
    }
    return viewer;
  }
  function photoFigure(url, caption) {
    const figure = document.createElement('figure');
    const img = document.createElement('img');
    img.src = url;
    img.alt = caption;
    img.loading = 'lazy';
    const label = document.createElement('figcaption');
    label.textContent = caption;
    figure.append(img, label);
    return figure;
  }
  function resultLink(href, label) {
    const link = document.createElement('a');
    link.href = href;
    link.textContent = label;
    return link;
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
  fetch(historyLevel ? '/jobs?level=' + encodeURIComponent(historyLevel) : '/jobs').then(async response => {
    if (!response.ok) throw new Error('Could not load the private upload history.');
    const runs = await response.json();
    if (uploadComparison) {
      const select = document.getElementById('compare-runs');
      const completed = runs.filter(run => run.has_model && run.provider !== 'mock');
      for (const run of completed) {
        const option = document.createElement('option');
        option.value = run.id;
        option.textContent = runLabel(run);
        select.append(option);
      }
      const hint = completed.length ? 'Select two or more runs. You can compare runs from the same level.'
                                    : 'Your completed AI generations will appear here.';
      status.textContent = hint;
      let revision = 0;
      select.addEventListener('change', async () => {
        const current = ++revision;
        uploadComparison.replaceChildren();
        const selected = [...select.selectedOptions].map(option => completed.find(run => run.id === option.value));
        const readings = [];
        status.textContent = selected.length < 2 ? hint : 'Checking source images…';
        for (const run of selected) {
          const panel = document.createElement('section');
          const title = document.createElement('h3');
          title.textContent = runLabel(run);
          const prefix = '/jobs/' + encodeURIComponent(run.id);
          const viewer = setupViewer(run, prefix);
          viewer.setAttribute('src', prefix + '/model');
          panel.append(title);
          if (run.has_original) panel.append(photoFigure(prefix + '/image', 'Original photo'));
          if (run.has_model_input) panel.append(photoFigure(prefix + '/model-input', 'Saved model input'));
          panel.append(viewer);
          if (run.has_ar) panel.append(openInAR(prefix + '/ar', prefix + '/image'));
          const metrics = document.createElement('p');
          panel.append(metrics, resultLink(prefix + '/qr.png', 'Private result QR'));
          if (run.published_qr) panel.append(resultLink(run.published_qr, 'Published dish QR'));
          readings.push(fetch(prefix + '/measurements').then(async response => {
            if (!response.ok) throw Error();
            const record = await response.json();
            const fields = {vertices: 'vertices', faces: 'triangles', resolution: 'mesh grid resolution',
                            glb_bytes: 'GLB bytes', elapsed_seconds: 'runner seconds', peak_rss_mib: 'MiB peak RSS'};
            metrics.textContent = Object.entries(fields).filter(([key]) => record[key] != null)
              .map(([key, unit]) => record[key].toLocaleString() + ' ' + unit).join(' · ') || 'Measurements unavailable.';
            return record.original_sha256;
          }).catch(() => { metrics.textContent = 'Measurements unavailable.'; return null; }));
          uploadComparison.append(panel);
        }
        linkCameras(uploadComparison, document.getElementById('sync-private'));
        const hashes = await Promise.all(readings);
        if (current !== revision || hashes.length < 2) return;
        status.textContent = hashes.includes(null) ? 'The original image is unavailable for at least one selected run.'
          : new Set(hashes).size === 1 ? 'The selected runs share identical original image bytes.'
          : 'The original files differ. Compare their inputs before interpreting differences.';
      });
      return;
    }
    const visible = runs.filter(run => (!historyLevel || run.generation_level === historyLevel)
                                    && (!requestedRun || run.id === requestedRun));
    status.textContent = visible.length ? '' : (requestedRun ? 'This result is unavailable in this history.'
                                     : 'Your uploads will appear here after you submit a photo.');
    for (const run of runs) {
      const pilotLabels = {
        'segmentation-pilot': 'Center-seeded mask',
        'segmentation-u2netp': 'U²-Net · automatic food mask',
        'segmentation-reviewed-plate': 'U²-Net · manually outlined plate',
      };
      for (const variant of run.segmentation_pilots || (run.has_segmentation_pilot ? ['segmentation-pilot'] : [])) {
        const list = document.getElementById('segmentation-history');
        if (!list || (requestedRun && requestedRun !== run.id)) continue;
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
      if ((historyLevel && historyLevel !== run.generation_level) || (requestedRun && requestedRun !== run.id)) continue;
      const card = document.createElement('article');
      const heading = document.createElement('h3');
      const prefix = '/jobs/' + encodeURIComponent(run.id);
      heading.textContent = run.name || 'Dish upload';
      card.append(heading);
      const meta = document.createElement('p');
      const label = {succeeded: 'Ready', queued: 'Queued', running: 'Generating', failed: 'Failed'};
      meta.textContent = [label[run.status] || run.status, segmentationMethod(run), run.created_at].filter(Boolean).join(' · ');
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
      if (run.has_mask) card.append(photoFigure(prefix + '/mask', 'Segmentation mask'));
      card.append(resultLink(prefix + '/qr.png', 'Private result QR'));
      if (run.published_qr) card.append(resultLink(run.published_qr, 'Published dish QR'));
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
