from score import normalize


def test_negative():
    assert normalize(-3) == 0


def test_positive():
    assert normalize(4) == 4
