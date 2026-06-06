import contextvm


def test_package_imports_with_version() -> None:
    assert contextvm.__version__ == "0.1.0"
