"""Read Watcom public records. Preserve every kind and duplicate."""
from struct import unpack_from

from .addresses import require


def read_publics(data, image):
    footer = len(data) - 14
    sig, _, _, _, _, lang, segments, length = unpack_from("<H4BHHI", data, footer)
    start = len(data) - length
    require(sig == 0x8386 and start == image["end"], "debug trailer does not meet LE image")
    section = start + lang + segments
    result = []
    while section < footer:
        require(section + 18 <= footer, "short section")
        mod, glob, addr, size, section_id = unpack_from("<4IH", data, section)
        require(18 <= mod <= glob < addr <= size <= footer - section, "bad debug section")
        cursor, stop = section + glob, section + addr
        while cursor < stop:
            require(cursor + 10 <= stop, "short public header")
            offset, segment, module, kind, length = unpack_from("<IHHBB", data, cursor)
            end = cursor + 10 + length
            name = data[cursor+10:end]
            require(end <= stop and name and all(33 <= b <= 126 for b in name),
                    "invalid public name or record boundary")
            require(1 <= segment <= len(image["objects"]), "invalid public segment")
            obj = image["objects"][segment-1]
            require(offset <= obj["size"] and (kind != 4 or obj["flags"] & 4),
                    "invalid public address or kind")
            marker = offset == obj["size"]
            result.append(dict(source="embedded", record=cursor, section=section_id,
                               module=module, kind=kind, name=name.decode("ascii"),
                               object=segment, offset=offset, end_marker=marker,
                               va=None if marker else obj["base"] + offset,
                               status="end marker" if marker else
                               "Beta2 public" if kind == 4 else "unsupported kind"))
            cursor = end
        section += size
    require(result and section == footer, "incomplete public stream")
    return result
