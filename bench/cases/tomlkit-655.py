import tomlkit


def test_literal_multiline_string_keeps_single_leading_newline():
    doc = tomlkit.document()
    doc["s"] = tomlkit.string("\n  aligned\n  strings\n", multiline=True, literal=True, escape=False)
    assert tomlkit.dumps(doc) == "s = '''\n  aligned\n  strings\n'''\n"
