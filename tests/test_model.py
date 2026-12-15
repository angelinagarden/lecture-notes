from lecture_notes.model import _restore_json_latex


def test_restore_json_latex_control_escapes_recursively():
    value = {"markdown": "\x08oxed \x0crac \theta \rho", "items": ["\text", "\tp(x)"]}
    restored = _restore_json_latex(value)
    assert restored["markdown"] == r"\boxed \frac \theta \rho"
    assert restored["items"] == [r"\text", "p(x)"]
