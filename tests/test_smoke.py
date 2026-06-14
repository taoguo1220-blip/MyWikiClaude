import wikiqa


def test_package_imports():
    assert wikiqa.__version__ == "0.1.0"


def test_main_callable():
    from wikiqa.__main__ import main

    assert callable(main)
