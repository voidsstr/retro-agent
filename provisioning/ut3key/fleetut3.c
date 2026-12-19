/*
 * FLEETUT3.EXE - give Unreal Tournament 3 its CD key on THIS box, at launch.
 *
 * UT3 keeps the key as [OnlineSubsystemGameSpy.OnlineSubsystemGameSpy]
 * EncryptedProductKey= in the per-user My Games\...\UTEngine.ini. The value is
 * a DPAPI blob written as three decimal digits per byte (it starts
 * "001000000000208140157223" = 01 00 00 00 d0 8c 9d df). UT3.exe 2.1
 * (CryptProtectData at 0xb6b090, entropy builder 0xb6af60) protects the ASCII
 * key WITH its dashes (19 bytes), flags CRYPTPROTECT_UI_FORBIDDEN, and 8 bytes
 * of entropy = the FIRST adapter's MAC from GetAdaptersInfo, zero-padded to 8,
 * dword0 ^ 0x004a6f65 and dword1 ^ 0x47726166. So a blob is bound to the user
 * AND the NIC: one captured on .186 asked for the key again on .123
 * (measured 2026-12-19). One staged constant cannot work; this runs per box.
 *
 * What it does (exit 0 unless the key file is missing):
 *  1. reads the key from <tree>\UTGame\Config\FleetCDKey.txt (staged literal,
 *     like an install.reg CD key - never in this source);
 *  2. if the user UTEngine.ini is missing, or its [IniVersion] 0=/1= do not
 *     equal the mtimes of Engine\Config\BaseEngine.ini / UTGame\Config\
 *     DefaultEngine.ini (UT3 then REBUILDS it from Default and the key is
 *     lost), writes <tree>\UTGame\Config\FleetUserEngine.ini there with those
 *     two lines set;
 *  3. if EncryptedProductKey does not decrypt to the key HERE, replaces it.
 * Every decision is printed, so a launcher log says what happened.
 */
#include <winsock2.h>
#include <windows.h>
#include <iphlpapi.h>
#include <wincrypt.h>
#include <shlobj.h>
#include <stdio.h>
#include <string.h>
#include <time.h>

static char g_tree[MAX_PATH];

static int entropy(BYTE e[8]) {
    static BYTE buf[0x2880];
    ULONG sz = sizeof buf;
    DWORD d0, d1;
    PIP_ADAPTER_INFO a;
    UINT n;
    memset(e, 0, 8);
    if (GetAdaptersInfo((PIP_ADAPTER_INFO)buf, &sz) != 0) return 0;
    a = (PIP_ADAPTER_INFO)buf;
    n = a->AddressLength; if (n > 8) n = 8;
    memcpy(e, a->Address, n);
    memcpy(&d0, e, 4); memcpy(&d1, e + 4, 4);
    d0 ^= 0x004a6f65UL; d1 ^= 0x47726166UL;
    memcpy(e, &d0, 4); memcpy(e + 4, &d1, 4);
    return 1;
}

static char *slurp(const char *p, size_t *len) {
    FILE *f = fopen(p, "rb"); char *b; long n;
    if (!f) return NULL;
    fseek(f, 0, SEEK_END); n = ftell(f); fseek(f, 0, SEEK_SET);
    b = (char *)malloc(n + 1); if (!b) { fclose(f); return NULL; }
    n = (long)fread(b, 1, n, f); fclose(f); b[n] = 0;
    if (len) *len = (size_t)n;
    return b;
}

static int spit(const char *p, const char *b, size_t n) {
    FILE *f = fopen(p, "wb"); size_t w;
    if (!f) return 0;
    w = fwrite(b, 1, n, f);
    return fclose(f) == 0 && w == n;
}

/* mtime as UT3 records it in [IniVersion]: unix seconds, "%f" */
static int mtime_str(const char *p, char *out, size_t cap) {
    WIN32_FILE_ATTRIBUTE_DATA a; ULONGLONG t;
    if (!GetFileAttributesExA(p, GetFileExInfoStandard, &a)) return 0;
    t = ((ULONGLONG)a.ftLastWriteTime.dwHighDateTime << 32) | a.ftLastWriteTime.dwLowDateTime;
    t = t / 10000000ULL - 11644473600ULL;
    _snprintf(out, cap, "%.6f", (double)t); out[cap - 1] = 0;
    return 1;
}

/* value of "<name>=" inside [section]; returns pointer into b and its length */
static char *ini_find(char *b, const char *section, const char *name, size_t *vlen) {
    char *s = b, *line; size_t nl = strlen(name); int in = 0;
    while (*s) {
        line = s;
        while (*s && *s != '\n') s++;
        if (*line == '[') in = (_strnicmp(line, section, strlen(section)) == 0);
        else if (in && _strnicmp(line, name, nl) == 0 && line[nl] == '=') {
            char *v = line + nl + 1, *e = v;
            while (*e && *e != '\r' && *e != '\n') e++;
            *vlen = (size_t)(e - v);
            return v;
        }
        if (*s) s++;
    }
    return NULL;
}

/* replace [v, v+vlen) in *b (len *n) with r */
static char *splice(char *b, size_t *n, char *v, size_t vlen, const char *r) {
    size_t rl = strlen(r), off = (size_t)(v - b);
    char *o = (char *)malloc(*n - vlen + rl + 1);
    memcpy(o, b, off); memcpy(o + off, r, rl);
    memcpy(o + off + rl, v + vlen, *n - off - vlen);
    *n = *n - vlen + rl; o[*n] = 0;
    free(b);
    return o;
}

static int decrypts_to(const char *digits, size_t dl, const char *key, const BYTE e[8]) {
    static BYTE blob[4096]; DWORD m = 0; size_t i;
    DATA_BLOB in, ent, out; int ok;
    for (i = 0; i + 3 <= dl && m < sizeof blob; i += 3) {
        char t[4] = { digits[i], digits[i + 1], digits[i + 2], 0 };
        if (t[0] < '0' || t[0] > '9') return 0;
        blob[m++] = (BYTE)atoi(t);
    }
    in.cbData = m; in.pbData = blob; ent.cbData = 8; ent.pbData = (BYTE *)e;
    memset(&out, 0, sizeof out);
    if (!CryptUnprotectData(&in, NULL, &ent, NULL, NULL, CRYPTPROTECT_UI_FORBIDDEN, &out)) return 0;
    ok = out.cbData == strlen(key) && memcmp(out.pbData, key, out.cbData) == 0;
    LocalFree(out.pbData);
    return ok;
}

static char *encrypt_digits(const char *key, const BYTE e[8]) {
    DATA_BLOB in, ent, out; char *d; DWORD i;
    in.cbData = (DWORD)strlen(key); in.pbData = (BYTE *)key;
    ent.cbData = 8; ent.pbData = (BYTE *)e;
    memset(&out, 0, sizeof out);
    if (!CryptProtectData(&in, NULL, &ent, NULL, NULL, CRYPTPROTECT_UI_FORBIDDEN, &out)) return NULL;
    d = (char *)malloc(out.cbData * 3 + 1);
    for (i = 0; i < out.cbData; i++) sprintf(d + i * 3, "%03u", out.pbData[i]);
    LocalFree(out.pbData);
    return d;
}

int main(void) {
    char p[MAX_PATH], docs[MAX_PATH], ini[MAX_PATH], dir[MAX_PATH];
    char base_t[64], def_t[64], *key, *b, *v, *k;
    size_t n, vl; BYTE e[8]; int fresh = 0;

    GetModuleFileNameA(NULL, g_tree, MAX_PATH);
    k = strrchr(g_tree, '\\'); if (k) *k = 0;

    _snprintf(p, MAX_PATH, "%s\\UTGame\\Config\\FleetCDKey.txt", g_tree);
    key = slurp(p, &n);
    if (!key) { printf("FLEETUT3: NO KEY FILE %s - UT3 will ask for its CD key\n", p); return 1; }
    for (k = key; *k && *k != '\r' && *k != '\n' && *k != ' '; k++) ;
    *k = 0;

    if (!entropy(e)) { printf("FLEETUT3: GetAdaptersInfo failed - left alone, UT3 may ask for its key\n"); return 0; }
    if (SHGetFolderPathA(NULL, CSIDL_PERSONAL, NULL, 0, docs) != S_OK) { printf("FLEETUT3: no Documents folder\n"); return 0; }
    _snprintf(dir, MAX_PATH, "%s\\My Games\\Unreal Tournament 3\\UTGame\\Config", docs);
    _snprintf(ini, MAX_PATH, "%s\\UTEngine.ini", dir);

    _snprintf(p, MAX_PATH, "%s\\Engine\\Config\\BaseEngine.ini", g_tree);
    if (!mtime_str(p, base_t, sizeof base_t)) base_t[0] = 0;
    _snprintf(p, MAX_PATH, "%s\\UTGame\\Config\\DefaultEngine.ini", g_tree);
    if (!mtime_str(p, def_t, sizeof def_t)) def_t[0] = 0;

    b = slurp(ini, &n);
    if (b) {
        size_t l0 = 0, l1 = 0;
        char *v0 = ini_find(b, "[IniVersion]", "0", &l0);
        char *v1 = ini_find(b, "[IniVersion]", "1", &l1);
        if (!v0 || !v1 || l0 != strlen(base_t) || l1 != strlen(def_t) ||
            strncmp(v0, base_t, l0) || strncmp(v1, def_t, l1)) {
            printf("FLEETUT3: UTEngine.ini is older than the tree's Base/DefaultEngine.ini - UT3 would rebuild it and drop the key; reseeding\n");
            free(b); b = NULL;
        }
    }
    if (!b) {
        _snprintf(p, MAX_PATH, "%s\\UTGame\\Config\\FleetUserEngine.ini", g_tree);
        b = slurp(p, &n);
        if (!b) { printf("FLEETUT3: NO TEMPLATE %s\n", p); return 1; }
        v = ini_find(b, "[IniVersion]", "0", &vl); if (v && base_t[0]) b = splice(b, &n, v, vl, base_t);
        v = ini_find(b, "[IniVersion]", "1", &vl); if (v && def_t[0]) b = splice(b, &n, v, vl, def_t);
        SHCreateDirectoryExA(NULL, dir, NULL);
        fresh = 1;
    }
    v = ini_find(b, "[OnlineSubsystemGameSpy.OnlineSubsystemGameSpy]", "EncryptedProductKey", &vl);
    if (!v) { printf("FLEETUT3: no EncryptedProductKey line in %s\n", ini); return 1; }
    if (!fresh && decrypts_to(v, vl, key, e)) { printf("FLEETUT3: key already valid for this box\n"); return 0; }
    k = encrypt_digits(key, e);
    if (!k) { printf("FLEETUT3: CryptProtectData failed %lu\n", GetLastError()); return 1; }
    b = splice(b, &n, v, vl, k);
    if (!spit(ini, b, n)) { printf("FLEETUT3: WRITE FAILED %s\n", ini); return 1; }
    printf("FLEETUT3: key %s for this box in %s\n", fresh ? "seeded (new UTEngine.ini)" : "re-encrypted", ini);
    return 0;
}
