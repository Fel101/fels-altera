"""Altera's picture labels: the picture's data alone, with the AI labels NPC Forge writes, and ComfyUI's request text dropped."""
import struct
import zlib

import pytest

from core import picture_label
from core.version import VERSION
from test_companion_images import PNG, _chunk, _png


def test_label_keeps_the_picture_and_drops_the_request():
    request = b"in a cafe with a latte; the companion's whole description and the reference names"
    raw = _png(request=request)
    out = picture_label.label(raw, ("SenseNova U1.6",))
    assert request not in out and b"prompt" not in out                      # ComfyUI's request is gone
    assert picture_label.labels(out) == {"fels:ai-generated": "true", "fels:made-by": f"Fel's Altera {VERSION}",
                                         "fels:models": '["SenseNova U1.6"]'}
    assert b"trainedAlgorithmicMedia" in out and b"XML:com.adobe.xmp" in out
    assert _chunk(b"IDAT", zlib.compress(b"\x00\xff\x00\x00")) in out      # the pixels are the same bytes


def test_labelling_again_changes_nothing():
    once = picture_label.label(_png(request=b"x"), ("SenseNova U1.6",))
    assert picture_label.label(once, ("SenseNova U1.6",)) == once
    assert picture_label.label(once) != once                                # but the model names are the caller's to give


def test_model_names_are_sorted_and_optional():
    assert picture_label.labels(picture_label.label(PNG))["fels:models"] == "[]"
    names = picture_label.labels(picture_label.label(PNG, ["b-model", "a-model", "a-model", "  "]))["fels:models"]
    assert names == '["a-model", "b-model"]'


@pytest.mark.parametrize("bad", [
    b"not a picture at all",
    PNG[:-6],                                                               # truncated before the end
    PNG[:-1] + bytes([PNG[-1] ^ 1]),                                        # a checksum no longer matches
    b"\x89PNG\r\n\x1a\n" + _chunk(b"tEXt", b"prompt\0x") + _chunk(b"IEND", b""),   # no header first
])
def test_bytes_that_are_not_a_labellable_picture_are_refused(bad):
    with pytest.raises(picture_label.PictureError):
        picture_label.label(bad)


def test_a_saved_file_is_labelled_once_in_place(tmp_path):
    path = tmp_path / "p-1.png"
    path.write_bytes(_png(request=b"the request"))
    assert picture_label.label_file(path) is True
    labelled = path.read_bytes()
    assert b"the request" not in labelled and picture_label.labels(labelled)["fels:ai-generated"] == "true"
    assert not (tmp_path / "p-1.png.labelling").exists()                    # the new bytes were moved into place
    assert picture_label.label_file(path) is False and path.read_bytes() == labelled
