"""Encodeur QR Code pur Python (mode Octets, niveau M) générant un SVG autonome.

Aucune dépendance native externe requise (compatible Windows/Linux hors ligne).
"""
from __future__ import annotations

# Capacité en octets (mode Byte, correction niveau M) pour versions 1..16
# Tuple: (version, total_codewords, ec_per_block, group1_blocks, group1_data, group2_blocks, group2_data)
_VERSIONS_M = (
    (1, 26, 10, 1, 16, 0, 0),
    (2, 44, 16, 1, 28, 0, 0),
    (3, 70, 26, 1, 44, 0, 0),
    (4, 100, 18, 2, 32, 0, 0),
    (5, 134, 24, 2, 43, 0, 0),
    (6, 172, 16, 4, 27, 0, 0),
    (7, 196, 18, 4, 31, 0, 0),
    (8, 242, 22, 2, 38, 2, 39),
    (9, 292, 22, 3, 36, 2, 37),
    (10, 346, 26, 4, 43, 1, 44),
    (11, 404, 30, 1, 50, 4, 51),
    (12, 466, 22, 6, 36, 2, 37),
    (13, 532, 22, 8, 37, 1, 38),
    (14, 581, 24, 4, 40, 5, 41),
    (15, 655, 24, 5, 41, 5, 42),
    (16, 733, 28, 7, 45, 3, 46),
)

_ALIGNMENT_POSITIONS = {
    1: (),
    2: (6, 18),
    3: (6, 22),
    4: (6, 26),
    5: (6, 30),
    6: (6, 34),
    7: (6, 22, 38),
    8: (6, 24, 42),
    9: (6, 26, 46),
    10: (6, 28, 50),
    11: (6, 30, 54),
    12: (6, 32, 58),
    13: (6, 34, 62),
    14: (6, 26, 46, 66),
    15: (6, 26, 48, 70),
    16: (6, 26, 50, 74),
}

# Tables GF(256) avec polynôme primitif 0x11D
_GF_EXP = [0] * 512
_GF_LOG = [0] * 256
_x = 1
for _i in range(255):
    _GF_EXP[_i] = _x
    _GF_EXP[_i + 255] = _x
    _GF_LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D


def _gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _GF_EXP[_GF_LOG[a] + _GF_LOG[b]]


def _rs_generator(degree: int) -> list[int]:
    poly = [1]
    for i in range(degree):
        root = _GF_EXP[i]
        nxt = [0] * (len(poly) + 1)
        for j, coeff in enumerate(poly):
            nxt[j] ^= coeff
            nxt[j + 1] ^= _gf_mul(coeff, root)
        poly = nxt
    return poly


def _rs_remainder(data: list[int], ec_len: int) -> list[int]:
    gen = _rs_generator(ec_len)
    buf = list(data) + [0] * ec_len
    for i in range(len(data)):
        factor = buf[i]
        if factor != 0:
            for j in range(1, len(gen)):
                buf[i + j] ^= _gf_mul(gen[j], factor)
    return buf[len(data):]


def _pick_version(byte_len: int) -> tuple[int, int, int, int, int, int, int]:
    for spec in _VERSIONS_M:
        ver, _tot, _ec, g1b, g1d, g2b, g2d = spec
        data_bytes = g1b * g1d + g2b * g2d
        count_bits = 8 if ver <= 9 else 16
        header_bits = 4 + count_bits
        if header_bits + byte_len * 8 <= data_bytes * 8:
            return spec
    raise ValueError("Payload QR trop volumineux.")


def _encode_data_codewords(raw: bytes, spec: tuple[int, int, int, int, int, int, int]) -> list[int]:
    ver, _tot, _ec, g1b, g1d, g2b, g2d = spec
    data_cap = g1b * g1d + g2b * g2d
    count_bits = 8 if ver <= 9 else 16
    bits: list[int] = []

    def push(val: int, width: int) -> None:
        for shift in range(width - 1, -1, -1):
            bits.append((val >> shift) & 1)

    push(0b0100, 4)          # mode Byte
    push(len(raw), count_bits)
    for b in raw:
        push(b, 8)
    max_bits = data_cap * 8
    term = min(4, max_bits - len(bits))
    push(0, term)
    if len(bits) % 8:
        push(0, 8 - (len(bits) % 8))

    out = [
        sum(bits[i + k] << (7 - k) for k in range(8))
        for i in range(0, len(bits), 8)
    ]
    pad_bytes = (0xEC, 0x11)
    idx = 0
    while len(out) < data_cap:
        out.append(pad_bytes[idx % 2])
        idx += 1
    return out


def _interleave_blocks(data: list[int], spec: tuple[int, int, int, int, int, int, int]) -> list[int]:
    _ver, _tot, ec_len, g1b, g1d, g2b, g2d = spec
    data_blocks: list[list[int]] = []
    ec_blocks: list[list[int]] = []
    pos = 0
    for _ in range(g1b):
        blk = data[pos:pos + g1d]
        pos += g1d
        data_blocks.append(blk)
        ec_blocks.append(_rs_remainder(blk, ec_len))
    for _ in range(g2b):
        blk = data[pos:pos + g2d]
        pos += g2d
        data_blocks.append(blk)
        ec_blocks.append(_rs_remainder(blk, ec_len))

    out: list[int] = []
    max_d = max(len(b) for b in data_blocks)
    for col in range(max_d):
        for blk in data_blocks:
            if col < len(blk):
                out.append(blk[col])
    for col in range(ec_len):
        for blk in ec_blocks:
            out.append(blk[col])
    return out


def _format_bits_m(mask: int) -> int:
    # Niveau M = 00 -> 5 bits = (0b00 << 3) | mask
    data = mask & 0x7
    rem = data << 10
    gen = 0b10100110111
    for bit in range(14, 9, -1):
        if (rem >> bit) & 1:
            rem ^= gen << (bit - 10)
    return ((data << 10) | rem) ^ 0b101010000010010


def _version_bits(ver: int) -> int:
    rem = ver << 12
    gen = 0b1111100100101
    for bit in range(17, 11, -1):
        if (rem >> bit) & 1:
            rem ^= gen << (bit - 12)
    return (ver << 12) | rem


def _build_matrix(ver: int, codewords: list[int]) -> list[list[int]]:
    n = 17 + 4 * ver
    grid = [[0] * n for _ in range(n)]
    func = [[False] * n for _ in range(n)]

    def set_func(r: int, c: int, val: int) -> None:
        if 0 <= r < n and 0 <= c < n:
            grid[r][c] = 1 if val else 0
            func[r][c] = True

    def place_finder(top: int, left: int) -> None:
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                r, c = top + dr, left + dc
                if not (0 <= r < n and 0 <= c < n):
                    continue
                if dr in (-1, 7) or dc in (-1, 7):
                    set_func(r, c, 0)
                elif dr in (0, 6) or dc in (0, 6) or (2 <= dr <= 4 and 2 <= dc <= 4):
                    set_func(r, c, 1)
                else:
                    set_func(r, c, 0)

    place_finder(0, 0)
    place_finder(0, n - 7)
    place_finder(n - 7, 0)

    # Motifs d'alignement
    pos = _ALIGNMENT_POSITIONS.get(ver, ())
    for r0 in pos:
        for c0 in pos:
            if func[r0][c0]:
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    dark = max(abs(dr), abs(dc)) != 1
                    set_func(r0 + dr, c0 + dc, 1 if dark else 0)

    # Motifs de synchronisation (timing)
    for i in range(8, n - 8):
        bit = 1 if i % 2 == 0 else 0
        if not func[6][i]:
            set_func(6, i, bit)
        if not func[i][6]:
            set_func(i, 6, bit)

    # Module noir fixe + zones réservées format/version
    set_func(4 * ver + 9, 8, 1)
    for i in range(9):
        if not func[8][i]:
            set_func(8, i, 0)
        if not func[i][8]:
            set_func(i, 8, 0)
    for i in range(8):
        if not func[8][n - 1 - i]:
            set_func(8, n - 1 - i, 0)
        if not func[n - 1 - i][8]:
            set_func(n - 1 - i, 8, 0)
    if ver >= 7:
        vbits = _version_bits(ver)
        for i in range(18):
            bit = (vbits >> i) & 1
            r, c = i // 3, n - 11 + (i % 3)
            set_func(r, c, bit)
            set_func(c, r, bit)

    # Placement des bits en zigzag
    bit_stream: list[int] = []
    for cw in codewords:
        for s in range(7, -1, -1):
            bit_stream.append((cw >> s) & 1)

    b_idx = 0
    col = n - 1
    upward = True
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(n - 1, -1, -1) if upward else range(n)
        for r in rows:
            for dc in (0, -1):
                c = col + dc
                if not func[r][c]:
                    grid[r][c] = bit_stream[b_idx] if b_idx < len(bit_stream) else 0
                    b_idx += 1
        col -= 2
        upward = not upward

    def apply_mask(mask_id: int) -> list[list[int]]:
        m = [row[:] for row in grid]
        for r in range(n):
            for c in range(n):
                if func[r][c]:
                    continue
                if mask_id == 0:
                    inv = (r + c) % 2 == 0
                elif mask_id == 1:
                    inv = r % 2 == 0
                elif mask_id == 2:
                    inv = c % 3 == 0
                elif mask_id == 3:
                    inv = (r + c) % 3 == 0
                elif mask_id == 4:
                    inv = ((r // 2) + (c // 3)) % 2 == 0
                elif mask_id == 5:
                    inv = ((r * c) % 2) + ((r * c) % 3) == 0
                elif mask_id == 6:
                    inv = (((r * c) % 2) + ((r * c) % 3)) % 2 == 0
                else:
                    inv = (((r + c) % 2) + ((r * c) % 3)) % 2 == 0
                if inv:
                    m[r][c] ^= 1
        fbits = _format_bits_m(mask_id)
        for i in range(6):
            bit = (fbits >> i) & 1
            m[i][8] = bit
            m[8][n - 1 - i] = bit
        m[7][8] = (fbits >> 6) & 1
        m[8][n - 7] = (fbits >> 6) & 1
        m[8][8] = (fbits >> 7) & 1
        m[8][n - 8] = (fbits >> 7) & 1
        m[8][7] = (fbits >> 8) & 1
        m[n - 7][8] = (fbits >> 8) & 1
        for i in range(9, 15):
            bit = (fbits >> i) & 1
            m[8][14 - i] = bit
            m[n - 15 + i][8] = bit
        return m

    def penalty(m: list[list[int]]) -> int:
        score = 0
        for r in range(n):
            run = 1
            for c in range(1, n):
                if m[r][c] == m[r][c - 1]:
                    run += 1
                    if run == 5:
                        score += 3
                    elif run > 5:
                        score += 1
                else:
                    run = 1
        for c in range(n):
            run = 1
            for r in range(1, n):
                if m[r][c] == m[r - 1][c]:
                    run += 1
                    if run == 5:
                        score += 3
                    elif run > 5:
                        score += 1
                else:
                    run = 1
        for r in range(n - 1):
            for c in range(n - 1):
                v = m[r][c]
                if v == m[r][c + 1] == m[r + 1][c] == m[r + 1][c + 1]:
                    score += 3
        dark = sum(sum(row) for row in m)
        pct = abs((dark * 100 // (n * n)) - 50) // 5
        return score + pct * 10

    candidates = [apply_mask(mid) for mid in range(8)]
    return min(candidates, key=penalty)


def encode_qr_matrix(text: str) -> list[list[int]]:
    raw = str(text or "").encode("utf-8")
    spec = _pick_version(len(raw))
    data = _encode_data_codewords(raw, spec)
    codewords = _interleave_blocks(data, spec)
    return _build_matrix(spec[0], codewords)


def make_qr_svg(text: str, *, quiet: int = 4, size: int = 200) -> str:
    """Retourne un SVG inline net et contrasté représentant le QR Code de ``text``."""
    matrix = encode_qr_matrix(text)
    n = len(matrix)
    vb = n + quiet * 2
    paths: list[str] = []
    for r, row in enumerate(matrix):
        c = 0
        while c < n:
            if row[c]:
                start = c
                while c < n and row[c]:
                    c += 1
                w = c - start
                paths.append(f"M{start + quiet},{r + quiet}h{w}v1h-{w}z")
            else:
                c += 1
    d = "".join(paths)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {vb} {vb}" '
        f'width="{int(size)}" height="{int(size)}" shape-rendering="crispEdges" '
        f'role="img" aria-label="QR Pairing Code">'
        f'<rect width="{vb}" height="{vb}" fill="#ffffff"/>'
        f'<path d="{d}" fill="#123026"/>'
        f"</svg>"
    )
