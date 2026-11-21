"""Build navigation and entry pages for the MenuAR site."""


def navigation(has_ar, current):
    entries = []
    if has_ar:
        entries.append(('ar.html', 'iPhone AR'))
    entries.extend((('results.html', 'Results'),
                    ('development-evidence.html', 'Development evidence'),
                    ('tools.html', 'Project tools')))
    items = []
    for path, label in entries:
        selected = ' aria-current="page"' if path == current else ''
        items.append(f'<li><a href="{path}"{selected}>{label}</a></li>')
    return ''.join(items)


def write_entry_pages(output, cards, has_ar, original, document, image, link, *, has_upload=False):
    hero_actions = link('results.html', 'Explore results', 'button')
    intro = 'Explore how a single food image becomes a 3D model.'
    ar_card = ''
    if has_ar:
        hero_actions = link('ar.html', 'Try iPhone AR', 'button')
        hero_actions += link('results.html', 'Explore results', 'button secondary')
        intro = 'Place a 3D food model on your table with iPhone AR.'
        ar_card = ('<article><h3>iPhone AR</h3><p>Open the burger in Quick Look from Safari.</p>'
                   f'{link("ar.html", "Open AR")}</article>')
    if has_upload:
        hero_actions += link('/upload', 'Upload a dish photo', 'button secondary')
    home = (
        '<div class="home-hero"><div><h1>MenuAR AI</h1>'
        f'<p>{intro}</p>'
        f'<div class="hero-actions">{hero_actions}</div></div>'
        f'<figure>{image(original, "Burger source image")}<figcaption>Original input from the recorded run</figcaption></figure></div>'
        '<section class="home-section"><h2>Explore the project</h2><div class="gallery">'
        f'{ar_card}'
        '<article><h3>Results</h3><p>Open the original image, processing steps, 3D result and its QR.</p>'
        f'{link("results.html", "View experiments")}</article>'
        '<article><h3>Project tools</h3><p>Compare models, find research evidence and manage the project.</p>'
        f'{link("tools.html", "Open project tools")}</article></div></section>'
    )
    document(output, 'index.html', 'Home', home)

    results = (
        '<div class="hero"><h1>Results</h1><p>Recorded inputs, methods, and measured results.</p>'
        f'<div class="hero-actions">{link("compare.html", "Compare 3D results", "button")}'
        f'{link("development-evidence.html", "See development evidence", "button secondary")}'
        '</div></div>'
        '<div class="gallery">' + ''.join(cards) + '</div>'
    )
    document(output, 'results.html', 'Results', results)

    groups = [
        ('Research', [
            ('research.html', 'Dashboard and experiment history'),
            ('compare.html', 'Interactive 3D comparison'),
            ('registry.html', 'Model registry'),
            ('quality.html', 'Quality and measurements'),
            ('failure-analysis.html', 'Observed defects'),
        ]),
        ('Presentation', [
            ('presentation.html', 'Presentation builder'),
            ('supervisor.html', 'Supervisor review'),
            ('phone-checks.html', 'Phone evidence checklist'),
            ('releases.html', 'Saved releases and reproducibility'),
        ]),
        ('Development', [
            ('development-evidence.html', 'Development evidence'),
            *([('/control/', 'Control Center')] if has_ar and not has_upload else []),
            ('https://github.com/Ayham823/MenuAR-AI/blob/feat/project-showcase/docs/project/SHOWCASE.md',
             'Showcase development guide'),
            ('https://github.com/Ayham823/MenuAR-AI/issues/1', 'Team coordination'),
        ]),
    ]
    sections = []
    for label, entries in groups:
        links = ''.join(f'<li>{link(href, text)}</li>' for href, text in entries)
        sections.append(f'<section><h2>{label}</h2><ul class="tool-list">{links}</ul></section>')
    document(output, 'tools.html', 'Project tools',
             '<div class="hero"><h1>Project tools</h1></div><div class="gallery">'
             + ''.join(sections) + '</div>')
