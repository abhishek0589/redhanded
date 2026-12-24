import black


def _format(src, mode):
    try:
        return black.format_file_contents(src, fast=False, mode=mode)
    except black.NothingChanged:
        return src


def test_two_fmt_skip_statements_in_a_row_stay_valid():
    src = "foo(a  # fmt: skip\n)\nbar(b  # fmt: skip\n)\n"
    out = _format(src, black.Mode())
    compile(out, "<out>", "exec")
