#!/usr/bin/env python3
"""Convert a binary PPM (P6) to PNG with no external deps."""
import sys, zlib, struct

def read_ppm(path):
    d = open(path, 'rb').read()
    assert d[:2] == b'P6'
    # parse header tokens
    idx = 2
    vals = []
    while len(vals) < 3:
        while idx < len(d) and d[idx] in b' \t\n\r':
            idx += 1
        if d[idx:idx+1] == b'#':
            while d[idx] not in b'\n':
                idx += 1
            continue
        start = idx
        while d[idx] not in b' \t\n\r':
            idx += 1
        vals.append(int(d[start:idx]))
    idx += 1  # single whitespace after maxval
    w, h, mx = vals
    pix = d[idx:idx + w*h*3]
    return w, h, pix

def write_png(path, w, h, pix):
    def chunk(typ, data):
        c = typ + data
        return struct.pack('>I', len(data)) + c + struct.pack('>I', zlib.crc32(c) & 0xffffffff)
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        raw += pix[y*w*3:(y+1)*w*3]
    png = b'\x89PNG\r\n\x1a\n'
    png += chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))
    png += chunk(b'IDAT', zlib.compress(bytes(raw), 9))
    png += chunk(b'IEND', b'')
    open(path, 'wb').write(png)

if __name__ == '__main__':
    w, h, pix = read_ppm(sys.argv[1])
    write_png(sys.argv[2], w, h, pix)
    print(f'{w}x{h} -> {sys.argv[2]}')
