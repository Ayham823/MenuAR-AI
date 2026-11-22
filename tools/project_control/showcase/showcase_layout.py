"""Build navigation and entry pages for the MenuAR site."""


def navigation(current):
    entries = [('results.html', 'Results'), ('tools.html', 'Project tools')]
    if current.startswith('triposr-') or current == 'faar-pilot.html':
        current = 'results.html'
    elif current == 'development-evidence.html':
        current = 'tools.html'
    items = []
    for path, label in entries:
        selected = ' aria-current="page"' if path == current else ''
        items.append(f'<li><a href="{path}"{selected}>{label}</a></li>')
    return ''.join(items)


def write_entry_pages(output, cards, research_cards, has_ar, original, document, image, link, *, has_upload=False):
    hero_actions = link('results.html', 'Explore results', 'button')
    intro = ('Explore food in 3D and try supported results in AR.'
             if has_ar else 'Explore how a single food image becomes a 3D model.')
    if has_upload:
        hero_actions += link('/upload', 'Upload a dish photo', 'button secondary')
    home = (
        '<div class="home-hero"><div><h1>MenuAR AI</h1>'
        f'<p>{intro}</p>'
        f'<div class="hero-actions">{hero_actions}</div></div>'
        f'<figure>{image(original, "Burger source image")}<figcaption>Original input from the recorded run</figcaption></figure></div>'
        '<section class="home-section"><h2>Explore the project</h2><div class="gallery">'
        '<article><h3>Results</h3><p>See the original images and interactive 3D results.'
        + (' Open supported models in AR.' if has_ar else '')
        + f'</p>{link("results.html", "View results")}</article>'
        '<article><h3>Project tools</h3><p>Compare models, find research evidence and manage the project.</p>'
        f'{link("tools.html", "Open project tools")}</article></div></section>'
    )
    document(output, 'index.html', 'Home', home)

    upload_history = ''
    if has_upload:
        upload_history = (
            '<section><h2>AI Evolution — My uploads</h2>'
            f'<p>{link("/upload", "Generate with Latest AI", "button")}</p>'
            f'<p>{link("/ai/triposr", "Level 1 — TripoSR")} · '
            f'{link("/ai/preprocessing", "Level 2 — Preprocessing")}</p>'
            '<details><summary>Compare two saved uploads</summary>'
            '<div class="split"><label>Level 1 <select id="compare-triposr">'
            '<option value="">Choose a result</option></select></label>'
            '<label>Level 2 <select id="compare-preprocessing">'
            '<option value="">Choose a result</option></select></label></div>'
            '<div id="upload-comparison" class="split"></div></details>'
            '<p id="upload-history-status" role="status">Loading your saved runs…</p>'
            '<h3>Level 1 — TripoSR</h3><div id="upload-history" class="gallery"></div>'
            '<h3>Level 2 — Preprocessing</h3><div id="preprocessing-history" class="gallery"></div>'
            '<details><summary>Planned levels</summary>'
            '<ol start="3"><li>PBR materials</li><li>Multi-View</li>'
            '<li>Advanced AI</li><li>Photorealistic AR</li></ol></details></section>'
        )
    results = (
        '<div class="hero"><h1>Results</h1><p>Recorded inputs, methods, and measured results.</p>'
        f'<div class="hero-actions">{link("compare.html", "Compare 3D results", "button")}</div></div>'
        + upload_history + '<h2>Quick AI — Saved examples</h2><div class="gallery">'
        + ''.join(cards) + '</div>'
        '<div class="gallery"><section><h2>High Quality</h2><p>Multi-view results are pending.</p></section>'
        '<section><h2>Studio Quality</h2><p>Controlled capture results are pending.</p></section></div>'
        '<h2>Research experiments</h2><div class="gallery">' + ''.join(research_cards) + '</div>'
    )
    document(output, 'results.html', 'Results', results, viewer=has_upload)

    groups = [
        ('Experiments and models', [
            ('compare.html', 'Compare models side by side'),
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
