"""Render the testing paths and evidence behind the MenuAR showcase."""


REPOSITORY = 'https://github.com/Ayham823/MenuAR-AI'
ARTIFACTS = (
    ('Image-to-3D on CPU', 'Recorded model runs',
     'See the original input, image preparation and generated mesh for both TripoSR runs.',
     (('results.html', 'Open recorded results'), ('compare.html', 'Compare the two meshes'))),
    ('Adaptive sampling', 'Measured synthetic experiment',
     'Read the validation errors from the sphere experiment. Food evaluation is pending.',
     (('faar-pilot.html', 'Open the pilot evidence'),)),
    ('Upload, review and publish', 'Local app checks',
     'The prototype can accept a new image, generate a model, and publish an approved dish to a customer menu with a QR code.',
     ((f'{REPOSITORY}/blob/feat/project-showcase/docs/evidence/MOCK_PIPELINE_VALIDATION.md', 'Read upload checks'),
      (f'{REPOSITORY}/blob/feat/project-showcase/docs/evidence/DISH_REVIEW_VALIDATION.md', 'Read review checks'),
      (f'{REPOSITORY}/blob/feat/project-showcase/docs/evidence/TRIPOSR_WORKER_CPU.md', 'Read the CPU worker run'))),
    ('Saved builds and project tracking', 'Versioned releases',
     'The release manifest records the code revision, run identifiers and asset checksums. GitHub tracks work and reviews.',
     (('releases.html', 'Open saved releases'), (f'{REPOSITORY}/issues', 'Open GitHub issues'))),
)


def write_development_evidence(output, has_ar, document, link, *, has_upload=False):
    mock_setup = f'{REPOSITORY}/blob/feat/mock-upload-pipeline/backend/README.md'
    worker_setup = f'{REPOSITORY}/blob/feat/triposr-worker/backend/README.md#run-with-triposr-on-cpu'
    ar_setup = (f'{REPOSITORY}/blob/feat/generated-quick-look/backend/README.md'
                '#generate-an-iphone-quick-look-package')
    old_versions = f'{REPOSITORY}/blob/feat/project-showcase/docs/project/EXECUTION_ORDER.md#versions-and-evidence'
    upload_action = (
        f'<p>{link("/upload", "Upload a dish photo", "button")}</p>'
        if has_upload else
        '<p>Start the local upload preview to generate a new mesh on your computer.</p>'
    )
    paths = (
        '<div class="split"><section><h2>Open a saved result</h2>'
        '<p>Use a result page or scan its QR on the phone. Rotate the saved model '
        'or open the experiment chart. Follow the phone checklist to record what happened.</p>'
        f'<div class="hero-actions">{link("results.html", "Browse saved results", "button")}'
        f'{link("phone-checks.html", "Phone checklist", "button secondary")}</div></section>'
        '<section><h2>Upload your own image</h2>'
        + upload_action + '<p>Use the mock worker for a fixed cube or the TripoSR CPU worker '
        'to reconstruct your image. Older app revisions can run in their own worktree, port and database.</p>'
        '<ul class="tool-list">'
        f'<li>{link(mock_setup, "Run the mock upload prototype")}</li>'
        f'<li>{link(worker_setup, "Generate a new mesh with TripoSR")}</li>'
        f'<li>{link(ar_setup, "Prepare a new upload for iPhone AR")}</li>'
        f'<li>{link(old_versions, "Run a previous app revision")}</li></ul>'
        '<p>A phone upload needs an accessible app server and a tested mobile upload flow.</p>'
        '</section></div>'
    )
    phone_links = []
    if has_ar:
        phone_links.append(('triposr-cpu.html#ar', 'Open the AR section in Results'))
    phone_links.extend((
        (f'{REPOSITORY}/blob/feat/generated-quick-look/docs/evidence/GENERATED_QUICK_LOOK.md',
         'Read the new-upload USDZ verification'),
        (f'{REPOSITORY}/issues/79', 'Track iPhone testing'),
        (f'{REPOSITORY}/issues/78', 'Track Android testing'),
    ))
    phone = (
        'Phone and AR',
        'iPhone observation reported',
        'The saved burger opened in iPhone Quick Look. A phone capture is pending. '
        'The app now exports USDZ for new uploads in the local test. Physical placement '
        'of newly generated models and Android AR still need separate tests.',
        phone_links,
    )
    cards = []
    for heading, status, description, destinations in (*ARTIFACTS, phone):
        links = ''.join(f'<li>{link(path, label)}</li>' for path, label in destinations)
        cards.append(f'<section><h3>{heading}</h3><p class="tag">{status}</p>'
                     f'<p>{description}</p><ul class="tool-list">{links}</ul></section>')
    body = (
        '<div class="hero"><h1>Development evidence</h1>'
        '<p>See what was built, how to try it and what still needs evidence.</p></div>'
        + paths + '<h2>What we have verified</h2><div class="gallery">'
        + ''.join(cards) + '</div>'
    )
    document(output, 'development-evidence.html', 'Development evidence', body)
