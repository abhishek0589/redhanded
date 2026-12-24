from enum import Enum

import tomlkit


class Color(str, Enum):
    RED = "red"


def test_str_subclass_values_dump_their_characters():
    doc = tomlkit.document()
    doc["color"] = Color.RED
    out = tomlkit.dumps(doc)
    assert out == 'color = "red"\n'
    assert tomlkit.parse(out)["color"] == "red"
