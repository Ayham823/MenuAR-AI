"""Build navigation and entry pages for the MenuAR site."""


from ai.level_registry import LEVELS


def navigation(current):
    entries = [('index.html', 'Home'), ('ai-levels.html', 'AI Levels'), ('compare.html', 'Compare &amp; AR')]
    if current.startswith('level-'):
        current = 'ai-levels.html'
    return ''.join(
        f'<li><a href="{path}"' + (' aria-current="page"' if path == current else '') + f'>{label}</a></li>'
        for path, label in entries
    )


def upload_comparison():
    return (
        '<section><h2>Compare your generations</h2>'
        '<p id="upload-history-status" role="status">Loading your saved runs…</p>'
        '<label>Completed generations <select multiple size="6" id="compare-runs"></select></label>'
        '<p><label><input type="checkbox" id="sync-private" checked> Link rotation and zoom</label></p>'
        '<div id="upload-comparison" class="split"></div></section>'
    )


def write_entry_pages(output, cards, research_cards, has_ar, original, document, image, link, *,
                      has_upload=False, segmentation_enabled=False):
    latest = link('/ai/latest', 'Generate with Latest AI', 'button') if has_upload else link(
        'ai-levels.html', 'Explore AI Levels', 'button')
    latest_status = '<p id="latest-generation" role="status"></p>' if has_upload else ''
    ar_example = 'triposr-cpu.html#ar' if has_ar else 'triposr-cpu.html'
    home = (
        '<div class="home-hero"><div><h1>MenuAR AI</h1>'
        '<p>Turn a dish photo into a 3D model and try it on your table in AR.</p>'
        f'{latest_status}<div class="hero-actions">{latest}{link(ar_example, "Open saved result", "button secondary")}</div></div>'
        f'<figure>{image(original, "Burger source image")}</figure></div>'
        '<section><h2>Best evaluated result</h2><p>A ranking is pending matched food references '
        'and physical-device evaluation.</p>' + link('compare.html', 'Compare the recorded results') + '</section>'
    )
    document(output, 'index.html', 'Home', home)

    levels = []
    for number, (key, name, description) in enumerate(LEVELS, 1):
        page = f'level-{key}.html'
        available = has_upload and (number <= 2 or key == 'segmentation' and segmentation_enabled)
        status = 'Planned'
        if number <= 2:
            status = 'Generation available' if available else 'Recorded reconstruction'
        elif number == 3:
            status = 'Experimental generation' if available else 'Experimental · generation unavailable'
        elif key == 'faar':
            status = 'Synthetic pilot · food training pending'
        preview = ''
        title = f'Level {number} — {name}'
        recorded = []
        if number <= 2:
            example = 'triposr-cpu' if number == 1 else 'triposr-preprocessed'
            preview = image(f'assets/{example}.png', f'Rendered {name} result')
            recorded.append(link(f'{example}.html', 'Original, model and run settings'))
            if number == 1 and (output / 'burger-from-upload.html').is_file():
                recorded.append(link('burger-from-upload.html', 'Website upload reconstruction'))
        elif key == 'faar':
            recorded.append(link('faar-pilot.html', 'Synthetic decoder pilot'))
        levels.append(f'<article>{preview}<h2>{link(page, title, "card-title")}</h2>'
                      f'<p class="tag">{status}</p><p>{description}</p></article>')
        actions = link('/ai/' + key, 'Upload and generate', 'button') if available else ''
        body = (f'<div class="hero"><p>{link("ai-levels.html", "All levels")}</p><h1>{title}</h1>'
                f'<p>{description}</p><p class="tag">{status}</p></div><div class="hero-actions">'
                + actions + link('compare.html', 'Compare results', 'button secondary') + '</div>')
        if recorded:
            body += '<section><h2>Recorded evidence</h2>' + ''.join(f'<p>{item}</p>' for item in recorded) + '</section>'
        if number <= 3:
            body += '<p>' + link('food-benchmark.html', 'Food benchmark and recorded runs') + '</p>'
        if has_upload and number <= 3:
            body += ('<section><h2>Your generations</h2><p id="upload-history-status" role="status">Loading saved runs…</p>'
                     f'<div id="upload-history" class="gallery" data-level="{key}"></div></section>')
            if number == 3:
                body += ('<section id="segmentation-pilots"><h2>Paired segmentation pilots</h2>'
                         '<div id="segmentation-history" class="gallery"><p>No paired pilots in this history.</p></div></section>')
        elif not recorded and number > 3:
            body += '<p>No food generation runs have been recorded for this pipeline.</p>'
        qr = f'assets/level-{key}-qr.png'
        body += (f'<details class="qr"><summary>Level QR</summary>{image(qr, "QR for " + title)}'
                 f'<p>{link(qr, "Save level QR")}</p></details>')
        document(output, page, title, body, viewer=has_upload and number <= 3)
    document(output, 'ai-levels.html', 'AI Levels',
             '<div class="hero"><h1>AI Levels</h1><p>Choose a version to generate or inspect.</p></div>'
             '<div class="gallery">' + ''.join(levels) + '</div><section><h2>Research and evidence</h2>'
             + ' · '.join((link('registry.html', 'Model registry'), link('research.html', 'Experiments'),
                           link('development-evidence.html', 'Development evidence'), link('supervisor.html', 'Supervisor review')))
             + '</section>')

    private = (
        '<p id="upload-history-status" role="status">Loading your saved runs…</p>'
        '<h2>Level 1 — TripoSR</h2><div id="upload-history" class="gallery"></div>'
        '<h2>Level 2 — Preprocessing</h2><div id="preprocessing-history" class="gallery"></div>'
        '<h2 id="segmentation-pilots">Level 3 — Food Segmentation</h2>'
        '<div id="segmentation-generations" class="gallery"></div>'
        '<div id="segmentation-history" class="gallery"><p>No private pilot results in this history.</p></div>'
        if has_upload else '<p>Open the private upload preview to see your generated models.</p>'
    )
    document(output, 'my-generations.html', 'My Generations',
             '<div class="hero"><h1>My Generations</h1></div>' + private, viewer=has_upload)
    document(output, 'results.html', 'Saved Examples',
             '<div class="hero"><h1>Saved Examples</h1></div><div class="gallery">' + ''.join(cards) + '</div>')
    document(output, 'research-results.html', 'Research Results',
             '<div class="hero"><h1>Research Results</h1></div><div class="gallery">'
             + ''.join(research_cards) + '</div>')

    groups = [
        ('Experiments and models', [
            ('results.html', 'Saved examples'),
            ('research-results.html', 'Research results'),
            ('research.html', 'View experiments and metrics'),
            ('registry.html', 'Model registry'),
            ('quality.html', 'Quality and measurements'),
        ]),
        ('Evidence and review', [
            ('development-evidence.html', 'Browse development evidence'),
            ('phone-checks.html', 'Check results on a phone'),
            ('failure-analysis.html', 'Inspect known defects'),
            ('supervisor.html', 'Supervisor review'),
            ('presentation.html', 'Build the presentation'),
        ]),
        ('Project management', [
            *([('/control/', 'Control Center')] if has_ar and not has_upload else []),
            ('releases.html', 'Saved releases and reproducibility'),
            ('https://github.com/Ayham823/MenuAR-AI/blob/feat/project-showcase/docs/project/SHOWCASE.md',
             'Showcase development guide'),
            ('https://github.com/Ayham823/MenuAR-AI/issues/1', 'Team coordination'),
        ]),
    ]
    sections = []
    for label, entries in groups:
        links = ''.join(f'<li>{link(href, text)}</li>' for href, text in entries)
        sections.append(f'<section><h2>{label}</h2><ul class="tool-list project-tool-links">{links}</ul></section>')
    document(output, 'tools.html', 'Project tools',
             '<div class="hero"><h1>Project tools</h1></div><div class="gallery">'
             + ''.join(sections) + '</div>')
