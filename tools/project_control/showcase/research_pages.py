"""Render academic views from measured experiments and documented reviews."""

from html import escape
import json
from zipfile import ZIP_DEFLATED, ZipFile

from review_evidence import digest, matching_review


def write_research(output, exhibits, reviews, document, image, link):
    by_key = {exhibit.key: exhibit for exhibit in exhibits}
    baseline, processed, pilot = (by_key[key] for key in ('triposr-cpu', 'triposr-preprocessed', 'faar-pilot'))
    model_count = sum(exhibit.model is not None for exhibit in exhibits)
    pilot_count = dict(pilot.metadata)['Measured training runs']
    panels = []
    for exhibit in exhibits:
        values = dict(exhibit.metadata)
        measure = values.get('Mesh') or f'{values["Adaptive + balanced point MSE"]} synthetic point MSE'
        review = matching_review(exhibit.key, exhibit.run_sha256, reviews)
        evidence_status = 'Visual evidence and measured run · ' + ('Reviewed' if review else 'Review pending')
        panels.append(f'<section><h2>{link(exhibit.key + ".html", exhibit.title)}</h2>'
                      f'{image(exhibit.poster, exhibit.title)}<p>{escape(measure)}</p>'
                      f'<p>{escape(evidence_status)}</p>'
                      f'<p><code>{exhibit.run_sha256[:12]}</code></p></section>')
    document(output, 'research.html', 'Research Dashboard',
             '<div class="hero"><h1>Research Dashboard</h1><p>Recorded experiments, graphs and run history.</p></div>'
             '<div class="gallery">' + ''.join(panels) + '</div><section><h2>Experiment History</h2>'
             '<p>Open the run records to compare input treatment, settings and measured outputs.</p><ul>'
             + ''.join(f'<li>{link(item.key + ".html", item.title)} · <code>{item.run_sha256[:12]}</code></li>'
                       for item in exhibits)
             + '</ul><p>' + link('compare.html', 'Compare reconstruction runs') + ' · '
             + link('registry.html', 'Compare decoder checkpoints and seeds') + '</p></section>')

    document(output, 'failure-analysis.html', 'Failure Analysis Gallery',
             '<div class="hero"><h1>Failure Analysis Gallery</h1>'
             '<p>Observed defects and the change that was tested.</p></div><div class="split">'
             f'<section><h2>Coarse geometry and gray surfaces</h2>{image(baseline.poster, "Original-input mesh")}'
             '<p>The exported mesh rendered successfully. Its silhouette and surfaces show coarse geometry. '
             'The available run cannot isolate the cause.</p><p>'
             + link(baseline.key + '.html', 'Open the original-input evidence') + '</p></section>'
             f'<section><h2>Preprocessing changed the mesh</h2>{image(processed.poster, "Processed-input mesh")}'
             '<p>We tried cropping and resizing before reconstruction. The output changed, and a calibrated '
             'comparison is still needed to establish an improvement.</p><p>'
             + link('compare.html', 'Open the comparison')
             + '</p></section></div><p>Both recorded exports produced viewable GLBs. A gallery of failed '
             'exports awaits documented failed reconstructions.</p>')

    document(output, 'quality.html', 'Quality Score',
             '<div class="hero"><h1>Quality Score</h1>'
             '<p>Measured values and the evidence required for an assessment.</p></div>'
             '<section><h2>Burger reconstructions</h2><p>Quality score pending for both recorded meshes. '
             'A valid score requires a calibrated reference and an agreed evaluation protocol.</p>'
             '<ul><li>Paired appearance: candidate LPIPS and SSIM.</li><li>Silhouette: IoU from matched views.</li>'
             '<li>Geometry: use aligned ground truth when available.</li></ul><p>'
             + link('compare.html', 'Open measured geometry, time and file size') + '</p></section>'
             '<section><h2>Synthetic sampling experiment</h2><p>The recorded score is validation point MSE '
             'on the synthetic target. Lower values represent lower error on that target.</p>'
             + image(pilot.poster, 'Measured synthetic validation point MSE') + '<p>'
             + link(pilot.key + '.html', 'Open the experiment settings and measurements') + '</p></section>')

    approved = []
    for exhibit in exhibits:
        review = matching_review(exhibit.key, exhibit.run_sha256, reviews)
        if review:
            approved.append(link(exhibit.key + '.html', exhibit.title) + ' · '
                            + link(review['review_url'], 'Independent review record'))
    status = '<ul>' + ''.join(f'<li>{entry}</li>' for entry in approved) + '</ul>' if approved else (
        '<p>There are no independently reviewed results registered for this build.</p>')
    document(output, 'supervisor.html', 'Supervisor Review',
             '<div class="hero"><h1>Supervisor Review</h1><p>Progress, reviewed results and open research decisions.</p></div>'
             f'<section><h2>Progress</h2><ul><li>{model_count} TripoSR reconstructions with recorded artifacts.</li>'
             f'<li>One synthetic sampling pilot with {escape(pilot_count)} measured runs.</li></ul></section>'
             '<section><h2>Independently reviewed results</h2>' + status + '<p>'
             + link('presentation.html', 'Open the review-filtered presentation') + '</p></section>'
             '<section><h2>Discussion notes</h2><ul><li>Confirm the licensed food sample and paired references.</li>'
             '<li>Agree on the quality metric and training budget.</li><li>Review physical phone evidence '
             'once captured.</li></ul></section><p>'
             + link('https://github.com/Ayham823/MenuAR-AI/issues/1', 'Team coordination and review notes on GitHub')
             + '</p>')
    document(output, 'releases.html', 'Release & Reproducibility',
             '<div class="hero"><h1>Release &amp; Reproducibility</h1>'
             '<p>Rebuild the evidence from versioned code and recorded inputs.</p></div>'
             '<section><h2>This showcase build</h2><p>'
             + link('release.json', 'Open the source and file digest manifest')
             + '</p><p>The portable archive contains the rendered showcase. Re-running inference also uses '
             'the original runtime, weights and input settings.</p><p>'
             + link('https://github.com/Ayham823/MenuAR-AI/blob/feat/project-showcase/docs/project/SHOWCASE.md',
                    'Reproduction and archive commands') + '</p></section><section><h2>Recorded runs</h2><ul>'
             + ''.join(f'<li>{link(item.key + ".html", item.title)}</li>' for item in exhibits)
             + '</ul></section>')


def write_release(output, exhibits, commit, base_url, archive):
    files = sorted(path for path in output.rglob('*') if path.is_file())
    manifest = {
        'source_commit': commit,
        'presentation_url': base_url,
        'runs': {item.key: {'run_sha256': item.run_sha256, 'reproduction': dict(item.metadata)}
                 for item in exhibits},
        'files_sha256': {str(path.relative_to(output)): digest(path) for path in files},
    }
    record = output / 'release.json'
    record.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    if archive is not None:
        with ZipFile(archive, 'x', compression=ZIP_DEFLATED) as bundle:
            for path in (*files, record):
                bundle.write(path, path.relative_to(output))
