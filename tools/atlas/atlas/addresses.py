"""Map LE pages for the two pinned images. No executable code is run."""
from struct import unpack_from


def require(condition, message):
    if not condition:
        raise ValueError(message)


def layout(data):
    require(len(data) >= 64 and data[:2] == b"MZ", "missing DOS header")
    header, = unpack_from("<I", data, 60)
    require(64 <= header <= len(data) - 196 and data[header:header+4] == b"LE\0\0",
            "missing LE header")

    def word(offset):
        return unpack_from("<I", data, header + offset)[0]

    count, page_size, last = word(0x14), word(0x28), word(0x2C)
    first = word(0x80)
    end = first + (count - 1) * page_size + last
    require(count > 0 and page_size == 4096 and 0 < last <= page_size and end <= len(data),
            "invalid physical pages")
    objects = []
    table, pages = header + word(0x40), header + word(0x48)
    fixups, records = header + word(0x68), header + word(0x6C)
    require(header + 196 <= table < table + 24 * word(0x44) <= pages and
            pages + count * 4 <= fixups and fixups + 4 * (count + 1) == records <= first,
            "invalid LE table bounds")
    for page in range(count):
        entry = pages + 4 * page
        require(int.from_bytes(data[entry:entry+4], "big") == (page + 1) << 8,
                "unsupported page order or flags")
    owners = {}
    for i in range(word(0x44)):
        size, base, flags, start, total, _ = unpack_from("<6I", data, table + 24 * i)
        require(size and base + size <= 2**32 and 1 <= start <= start + total <= count + 1,
                "bad object bounds")
        require(all(base >= obj["base"] + obj["size"] or base + size <= obj["base"]
                    for obj in objects), "overlapping objects")
        file_start = first + (start - 1) * page_size
        if total == 0:
            # A zero-page object is all zero-filled memory. Only the observed form is accepted:
            # non-executable, with its page start one past the last physical page (as in S.EXE).
            require(start == count + 1 and not flags & 4, "invalid zero-page object")
            backed = 0
        else:
            backed = min(total * page_size, size, end - file_start)
        require(backed >= 0 and (total - 1) * page_size < size, "invalid object pages")
        objects.append(dict(number=i+1, base=base, size=size, flags=flags,
                            file_start=file_start, backed=backed))
        for page in range(start, start + total):
            require(page not in owners, "shared LE page")
            owners[page] = (i+1, (page - start) * page_size)
    require(len(owners) == count, "unowned LE page")
    return dict(objects=objects, end=end, owners=owners, fixups=fixups,
                records=records, records_end=header + word(0x70), first=first)


def locate(objects, *, va=None, file=None, segment=None, offset=None):
    """Resolve exactly one coordinate. A segment on a VA is a constraint."""
    require(sum(x is not None for x in (va, file, offset)) == 1, "choose one address")
    require(offset is None or segment is not None, "object offset needs a segment")
    found = []
    for obj in objects:
        if segment is not None and obj["number"] != segment:
            continue
        if file is not None:
            pos = file - obj["file_start"]
            if not 0 <= pos < obj["backed"]:
                continue
        else:
            pos = offset if va is None else va - obj["base"]
        if 0 <= pos < obj["size"]:
            backed = pos < obj["backed"]
            found.append(dict(object=obj["number"], offset=pos, va=obj["base"] + pos,
                              file=obj["file_start"] + pos if backed else None,
                              storage="file" if backed else "zero-filled"))
    require(len(found) == 1, "address outside selected object or ambiguous")
    return found[0]
