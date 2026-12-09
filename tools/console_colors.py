# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Deterministic 15-color reduction for Neo Geo hardware palettes."""
from collections import Counter


def quantize(pixels):
    colors = Counter(value for value in pixels if value & 1)
    palette = [0] + [value for value, count in sorted(colors.items(), key=lambda item: (-item[1], item[0]))[:15]]
    palette += [0] * (16-len(palette))
    def channels(value):
        return value >> 11, (value >> 6) & 31, (value >> 1) & 31
    converted = {0: 0}
    for value in colors:
        r, g, b = channels(value)
        candidates = [i for i in range(1, 16) if palette[i] & 1]
        converted[value] = min(candidates, key=lambda i: sum((a-b)**2 for a, b in zip((r,g,b), channels(palette[i]))))
    return palette, [converted.get(value, 0) for value in pixels]
