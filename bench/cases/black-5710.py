import black


def _format(src, mode):
    try:
        return black.format_file_contents(src, fast=False, mode=mode)
    except black.NothingChanged:
        return src


def test_preview_keeps_parens_dict_value_needs_when_key_has_operator():
    src = 'ranges = {name + "_range": (lo, hi)}\n'
    out = _format(src, black.Mode(preview=True))
    assert "(lo, hi)" in out
