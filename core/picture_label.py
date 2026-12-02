"""Fel's Altera's labels for the pictures it makes.

A picture Altera draws is saved with its picture data only, plus the same "made by AI" labels NPC Forge writes (contract 15):
the `fels:` text fields, and IPTC's "trained algorithmic media" source type in XMP. ComfyUI's own text fields are dropped.
Its `prompt` field holds the whole request, the companion's scene and the names of the reference pictures.
"""
import binascii
import json
import os
import struct
from pathlib import Path

from core.version import VERSION

MADE_BY = f"Fel's Altera {VERSION}"
SIGNATURE = b"\x89PNG\r\n\x1a\n"
# What a picture keeps: its size and pixels, palette and transparency, and the colour descriptions. Text, time stamps, and
# any other chunk are dropped.
KEPT = frozenset({b"IHDR", b"PLTE", b"tRNS", b"gAMA", b"cHRM", b"sRGB", b"iCCP", b"IDAT", b"IEND"})
FIELDS = (b"fels:ai-generated", b"fels:made-by", b"fels:models")
XMP_KEY = b"XML:com.adobe.xmp"
AI_SOURCE = "http://cv.iptc.org/newscodes/digitalsourcetype/trainedAlgorithmicMedia"
XMP = ('<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
       '<rdf:Description rdf:about="" xmlns:Iptc4xmpExt="http://iptc.org/std/Iptc4xmpExt/2008-02-29/">'
       f'<Iptc4xmpExt:DigitalSourceType rdf:resource="{AI_SOURCE}"/>'
       '</rdf:Description></rdf:RDF></x:xmpmeta>')


class PictureError(ValueError):
    """The bytes are not a PNG picture that can be labelled."""


def _chunks(data):
    """Every chunk of a PNG, as (kind, whole chunk bytes), checked for length and CRC."""
    if not data.startswith(SIGNATURE):
        raise PictureError("Not a PNG picture.")
    offset, out = len(SIGNATURE), []
    while True:
        if offset + 12 > len(data):
            raise PictureError("Truncated PNG.")
        length, kind = struct.unpack_from(">I4s", data, offset)
        end = offset + 12 + length
        if end > len(data):
            raise PictureError("Truncated PNG.")
        if binascii.crc32(data[offset + 4:end - 4]) & 0xFFFFFFFF != struct.unpack_from(">I", data, end - 4)[0]:
            raise PictureError("A PNG chunk fails its checksum.")
        out.append((kind, data[offset:end]))
        offset = end
        if kind == b"IEND":
            break
    if not out or out[0][0] != b"IHDR" or not any(kind == b"IDAT" for kind, _ in out):
        raise PictureError("Not a PNG picture.")
    return out


def _text_chunk(key, value):
    """An uncompressed iTXt chunk: keyword, no compression, no language, no translated keyword, then the text."""
    body = key + b"\0\0\0\0\0" + value.encode("utf-8")
    chunk = b"iTXt" + body
    return struct.pack(">I", len(body)) + chunk + struct.pack(">I", binascii.crc32(chunk) & 0xFFFFFFFF)


def label(png, models=()):
    """The picture's data alone, with Altera's AI labels. `models` names the models that drew it; leave it empty when they are
    not known. Labelling a picture that is already labelled gives the same bytes."""
    chunks = _chunks(png)
    names = sorted({str(name).strip() for name in models if str(name).strip()})
    texts = [_text_chunk(b"fels:ai-generated", "true"), _text_chunk(b"fels:made-by", MADE_BY),
             _text_chunk(b"fels:models", json.dumps(names, ensure_ascii=False)), _text_chunk(XMP_KEY, XMP)]
    kept = [raw for kind, raw in chunks if kind in KEPT]
    return b"".join([SIGNATURE, kept[0]] + texts + kept[1:])


def labels(png):
    """The `fels:` text fields of a picture, as {name: text}. For checks and tests."""
    found = {}
    for kind, raw in _chunks(png):
        if kind != b"iTXt":
            continue
        key, _, rest = raw[8:-4].partition(b"\0")
        if key in FIELDS:
            found[key.decode("ascii")] = rest[4:].decode("utf-8")      # four bytes of flags and empty tags come first
    return found


def label_file(path):
    """Label a saved picture in place. A picture that already carries the AI label is left alone. Returns True when the file
    changed. The new bytes are written beside it and moved over it, so a reader never sees half a picture."""
    path = Path(path)
    data = path.read_bytes()
    if labels(data).get("fels:ai-generated") == "true":
        return False
    labelled = label(data)
    temporary = path.with_name(path.name + ".labelling")
    temporary.write_bytes(labelled)
    os.replace(temporary, path)
    return True
