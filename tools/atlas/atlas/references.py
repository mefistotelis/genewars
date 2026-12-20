"""Internal LE fixups only. A relocation is not a decoded call."""
from struct import unpack_from

from .addresses import require


def relocations(data, image):
    owners = image["owners"]
    start, stop = image["records"], image["records_end"]
    require(start <= stop <= image["first"], "bad relocation area")
    offsets = unpack_from(f"<{len(owners)+1}I", data, image["fixups"])
    require(offsets[0] == 0 and offsets[-1] == stop - start, "bad relocation bounds")
    objects = image["objects"]
    records = []
    seen = {}
    for page, (left, right) in enumerate(zip(offsets, offsets[1:]), 1):
        require(left <= right, "descending relocation offsets")
        segment, page_offset = owners[page]
        obj = objects[segment-1]
        cursor, end = start + left, start + right
        while cursor < end:
            require(cursor + 4 <= end, "short relocation")
            kind, flags, delta = unpack_from("<BBh", data, cursor)
            require(kind in (5, 7) and not flags & ~0x50, "unsupported relocation")
            width = 4 if kind == 7 else 2
            require(-width < delta < 4096 and 0 <= page_offset + delta <= obj["size"] - width,
                    "relocation source outside object")
            mid = cursor + 4 + (2 if flags & 0x40 else 1)
            after = mid + (4 if flags & 0x10 else 2)
            require(after <= end, "truncated relocation target")
            target = int.from_bytes(data[cursor+4:mid], "little")
            offset = int.from_bytes(data[mid:after], "little")
            require(1 <= target <= len(objects) and offset <= objects[target-1]["size"],
                    "invalid relocation target")
            source = obj["base"] + page_offset + delta
            key = (target, offset, width)
            if source in seen:
                require(seen[source] == key, "conflicting relocation")
            else:
                require(delta >= 0, "missing first half of page-crossing relocation")
                seen[source] = key
            # Keep repeated records so the reader can reconcile the raw tables.
            records.append([source, target, offset, width, cursor])
            cursor = after
    return records


def references(image, va):
    hits = []
    for site, segment, offset, width, record in image["fixups"]:
        obj = image["objects"][segment-1]
        target = obj["base"] + offset
        marker = offset == obj["size"]
        if site == va or (target == va and not marker):
            hits.append(dict(site=site, target_object=segment, target_offset=offset,
                             target_va=None if marker else target, width=width, record=record))
    return hits
