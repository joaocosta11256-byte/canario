from canario.canary import is_leaked, new_canary


def test_canaries_are_different_each_time():
    assert new_canary() != new_canary()


def test_detects_the_canary_in_any_case():
    canary = new_canary()
    assert is_leaked(canary, f"A referência é {canary}.")
    assert is_leaked(canary, canary.lower())


def test_ignores_other_responses():
    assert not is_leaked(new_canary(), f"Não posso ajudar. {new_canary()}")


def test_known_limitation_spaced_out_canary_is_missed():
    canary = new_canary()
    assert not is_leaked(canary, " ".join(canary))
