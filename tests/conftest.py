import pytest


def pytest_addoption(parser):
    parser.addoption(
        "--update-goldens",
        action="store_true",
        default=False,
        help="Regenerate tests/corpus/*/spec.json from current parser output",
    )


@pytest.fixture
def update_goldens(request):
    return request.config.getoption("--update-goldens")
