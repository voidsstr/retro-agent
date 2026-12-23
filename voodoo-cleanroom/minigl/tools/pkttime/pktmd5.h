/* SPDX-License-Identifier: MIT */
/*
 * pktmd5.h - MD5 (RFC 1321) over a buffer in memory, for pkttime: a run on a box says which
 * bytes it read (run243.py compares the digest with the recording it sent). No C runtime:
 * loops and shifts only. Part of mglx (voodoo-cleanroom/minigl), MIT licence: see
 * ../../README.md. tests/python/test_minigl_pkttime.py builds it for the host and checks it
 * against Python's hashlib.
 */
#ifndef PKTMD5_H
#define PKTMD5_H

/* floor(|sin(i + 1)| * 2^32), i = 0..63 */
static const FxU32 pkt_md5_k[64] = {
    0xd76aa478u, 0xe8c7b756u, 0x242070dbu, 0xc1bdceeeu,
    0xf57c0fafu, 0x4787c62au, 0xa8304613u, 0xfd469501u,
    0x698098d8u, 0x8b44f7afu, 0xffff5bb1u, 0x895cd7beu,
    0x6b901122u, 0xfd987193u, 0xa679438eu, 0x49b40821u,
    0xf61e2562u, 0xc040b340u, 0x265e5a51u, 0xe9b6c7aau,
    0xd62f105du, 0x02441453u, 0xd8a1e681u, 0xe7d3fbc8u,
    0x21e1cde6u, 0xc33707d6u, 0xf4d50d87u, 0x455a14edu,
    0xa9e3e905u, 0xfcefa3f8u, 0x676f02d9u, 0x8d2a4c8au,
    0xfffa3942u, 0x8771f681u, 0x6d9d6122u, 0xfde5380cu,
    0xa4beea44u, 0x4bdecfa9u, 0xf6bb4b60u, 0xbebfbc70u,
    0x289b7ec6u, 0xeaa127fau, 0xd4ef3085u, 0x04881d05u,
    0xd9d4d039u, 0xe6db99e5u, 0x1fa27cf8u, 0xc4ac5665u,
    0xf4292244u, 0x432aff97u, 0xab9423a7u, 0xfc93a039u,
    0x655b59c3u, 0x8f0ccc92u, 0xffeff47du, 0x85845dd1u,
    0x6fa87e4fu, 0xfe2ce6e0u, 0xa3014314u, 0x4e0811a1u,
    0xf7537e82u, 0xbd3af235u, 0x2ad7d2bbu, 0xeb86d391u,
};

/* the rotations, four per round */
static const unsigned char pkt_md5_s[16] = {7, 12, 17, 22, 5, 9, 14, 20, 4, 11, 16, 23, 6, 10, 15, 21};

static void pkt_md5_block(FxU32 h[4], const unsigned char *p)
{
    FxU32 w[16], a = h[0], b = h[1], c = h[2], d = h[3], f, t;
    int i, g, r;

    for (i = 0; i < 16; i++)
        w[i] = (FxU32)p[4 * i] | (FxU32)p[4 * i + 1] << 8 | (FxU32)p[4 * i + 2] << 16 |
               (FxU32)p[4 * i + 3] << 24;
    for (i = 0; i < 64; i++) {
        if (i < 16) {
            f = (b & c) | (~b & d);
            g = i;
        } else if (i < 32) {
            f = (d & b) | (~d & c);
            g = (5 * i + 1) & 15;
        } else if (i < 48) {
            f = b ^ c ^ d;
            g = (3 * i + 5) & 15;
        } else {
            f = c ^ (b | ~d);
            g = (7 * i) & 15;
        }
        r = pkt_md5_s[(i >> 4) * 4 + (i & 3)];
        t = d;
        d = c;
        c = b;
        f = a + f + pkt_md5_k[i] + w[g];
        b = b + ((f << r) | (f >> (32 - r)));
        a = t;
    }
    h[0] += a;
    h[1] += b;
    h[2] += c;
    h[3] += d;
}

/* hex: 32 lower-case digits and a 0 */
static void pkt_md5_hex(const unsigned char *p, FxU32 n, char hex[33])
{
    static const char dig[] = "0123456789abcdef";
    FxU32 h[4] = {0x67452301u, 0xefcdab89u, 0x98badcfeu, 0x10325476u};
    unsigned char tail[128];
    FxU32 i, full = n & ~63u, rest = n - full, tlen = rest < 56 ? 64 : 128;
    FxU32 lo = n << 3, hi = n >> 29;

    for (i = 0; i < full; i += 64)
        pkt_md5_block(h, p + i);
    for (i = 0; i < rest; i++)
        tail[i] = p[full + i];
    tail[rest] = 0x80;
    for (i = rest + 1; i < tlen - 8; i++)
        tail[i] = 0;
    for (i = 0; i < 4; i++) {
        tail[tlen - 8 + i] = (unsigned char)(lo >> (8 * i));
        tail[tlen - 4 + i] = (unsigned char)(hi >> (8 * i));
    }
    pkt_md5_block(h, tail);
    if (tlen == 128)
        pkt_md5_block(h, tail + 64);
    for (i = 0; i < 16; i++) {
        unsigned char b = (unsigned char)(h[i >> 2] >> (8 * (i & 3)));
        hex[2 * i] = dig[b >> 4];
        hex[2 * i + 1] = dig[b & 15];
    }
    hex[32] = 0;
}

#endif
