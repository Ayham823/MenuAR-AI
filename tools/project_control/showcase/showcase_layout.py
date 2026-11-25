"""Build navigation and entry pages for the MenuAR site."""


LEVELS = (
    ('triposr', 'TripoSR', 'Single-image reconstruction with the pinned CPU model.'),
    ('preprocessing', 'Preprocessing', 'Crop transparent borders, resize, and pad before running TripoSR.'),
    ('segmentation', 'Food Segmentation', 'Separate the dish from its background with an existing segmentation tool.'),
    ('advanced', 'Advanced Image-to-3D', 'Compare stronger single-image models using pretrained weights.'),
    ('geometry', 'Geometry Refinement', 'Improve mesh shape, surface defects, and fine detail.'),
    ('pbr', 'PBR Texturing', 'Add physically based color, roughness, and reflectance.'),
    ('multi-view', 'Multi-View Reconstruction', 'Reconstruct one dish from several photographs.'),
    ('studio', 'Studio 3D Reconstruction', 'Use a controlled capture setup with overlapping views.'),
    ('fine-tuning', 'Food-Specific Fine-Tuning', 'Adapt a selected model using licensed food data.'),
    ('faar', 'FAAR Adaptive Training', 'Compare adaptive training with a matched conventional training run.'),
    ('view-selection', 'Intelligent View Selection', 'Suggest the next capture angle and compare a learned agent against a fixed capture sequence.'),
    ('photorealistic', 'Photorealistic Food AR', 'Combine the best validated reconstruction, materials, and AR settings.'),
)


def navigation(current):
    entries = [('index.html', 'Home'), ('ai-levels.html', 'AI Levels'),
               ('my-generations.html', 'My Generations'), ('compare.html', 'Compare &amp; AR'),
               ('tools.html', 'Project Tools')]
    return ''.join(
        f'<li><a href="{path}"' + (' aria-current="page"' if path == current else '') + f'>{label}</a></li>'
        for path, label in entries
    )


def upload_comparison():
    return (
        '<section><h2>Compare your generations</h2>'
        '<p id="upload-history-status" role="status">Loading your saved runs…</p>'
        '<div class="split"><label>Level 1 <select id="compare-triposr">'
        '<option value="">Choose a result</option></select></label>'
        '<label>Level 2 <select id="compare-preprocessing">'
        '<option value="">Choose a result</option></select></label>'
        '<label>Level 3 · automatic <select id="compare-segmentation">'
        '<option value="">Choose a result</option></select></label>'
        '<label>Level 3 · reviewed plate <select id="compare-reviewed">'
        '<option value="">Choose a result</option></select></label></div>'
        '<div id="upload-comparison" class="split"></div></section>'
    )


def write_entry_pages(output, cards, research_cards, has_ar, original, document, image, link, *,
                      has_upload=False, segmentation_enabled=False):
    latest = link('/upload', 'Generate with Latest AI', 'button') if has_upload else link(
        'ai-levels.html', 'Explore AI Levels', 'button')
    home = (
        '<div class="home-hero"><div><h1>MenuAR AI</h1>'
        '<p>Turn a dish photo into a 3D model and try it on your table in AR.</p>'
        f'<div class="hero-actions">{latest}</div></div>'
        f'<figure>{image(original, "Burger source image")}</figure></div>'
    )
    document(output, 'index.html', 'Home', home)

    levels = []
    for number, (key, name, description) in enumerate(LEVELS, 1):
        available = number <= 2
        status = ('Generation available' if has_upload else 'Saved example') if available else 'Planned'
        actions = ''
        preview = ''
        if available:
            result = 'triposr-cpu.html' if number == 1 else 'triposr-preprocessed.html'
            preview = image(f'assets/{result[:-5]}.png', f'Actual {name} result')
            generate = link('/ai/' + key, 'Generate', 'button') if has_upload else ''
            actions = (f'<div class="hero-actions">{generate}'
                       f'{link(result, "Saved example", "button secondary")}'
                       f'{link(f"assets/level-{number}-qr.png", "Level QR", "button secondary")}</div>')
        if key == 'segmentation':
            status = 'Research pilot · AR test pending'
            if has_upload:
                actions = link('my-generations.html#segmentation-pilots', 'View private pilot results', 'button secondary')
                if segmentation_enabled:
                    status = 'Experimental generation · AR test pending'
                    actions = ('<div class="hero-actions">' + link('/ai/segmentation', 'Generate', 'button')
                               + actions + link('assets/level-3-qr.png', 'Level QR', 'button secondary') + '</div>')
        levels.append(f'<article>{preview}<h2>Level {number} — {name}</h2>'
                      f'<p class="tag">{status}</p><p>{description}</p>{actions}</article>')
    document(output, 'ai-levels.html', 'AI Levels',
             '<div class="hero"><h1>AI Levels</h1><p>Choose a version to generate or inspect.</p></div>'
             '<div class="gallery">' + ''.join(levels) + '</div>')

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
