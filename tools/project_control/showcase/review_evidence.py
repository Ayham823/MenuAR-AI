"""Match documented experiment reviews to immutable run evidence."""

from hashlib import sha256
import json
from pathlib import Path
import re


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def load_reviews(path: Path | None):
    if path is None:
        return {}
    reviews = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(reviews, dict):
        raise ValueError('Review records must be keyed by exhibit ID')
    for key, record in reviews.items():
        if (not isinstance(record, dict)
                or not re.fullmatch('[0-9a-f]{64}', record.get('run_sha256', ''))
                or not re.fullmatch('[A-Za-z0-9-]{1,39}', record.get('reviewer', ''))
                or not re.fullmatch(r'https://github\.com/Ayham823/MenuAR-AI/issues/\d+#issuecomment-\d+',
                                    record.get('review_url', ''))):
            raise ValueError(f'Invalid review record for {key}')
    return reviews


def matching_review(key, run_sha256, reviews):
    review = reviews.get(key)
    if review and review['run_sha256'] == run_sha256:
        return review
    return None
