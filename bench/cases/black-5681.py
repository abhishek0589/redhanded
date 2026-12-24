import black


def _format(src, mode):
    try:
        return black.format_file_contents(src, fast=False, mode=mode)
    except black.NothingChanged:
        return src


def test_backslash_only_line_inside_fmt_off_is_left_alone():
    src = "# fmt: off\nx = [1,\n     2] + \\\n    \\\n    [3]\n# fmt: on\n"
    assert _format(src, black.Mode()) == src
