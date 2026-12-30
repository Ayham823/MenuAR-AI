import sys

import fa_monbv


def test_python_version():
    assert sys.version_info[:2] == (3, 12)


def test_project_version():
    assert fa_monbv.__version__ == "0.1.0"


def test_research_modules():
    from fa_monbv import mathematics
    from fa_monbv import geometry
    from fa_monbv import algorithms

    assert mathematics is not None
    assert geometry is not None
    assert algorithms is not None