/* PROGRAM_TAGS (vst.json "defines", a C string "<category>=<tag>;..."): the host's preset list names each program "<tag> <name>",
 * from the engine's get_param("preset_category:<index>"), as OxZygen's own names read ("VOX Angel Lead"). MPC's PRESET menu is one
 * flat list, so the tag is how a player sees the category there; the engine's own names (its browser, favourites) stay as they
 * are. A first word that only repeats the category goes ("AMAPIANO" > "Amapiano Keys" reads "AMA Keys"). A category with no tag
 * (or none at all) leaves the name alone. A tagged name too long for the host is cut at a word, not inside one. Included by vst2_wrap.c and vst3_wrap.c. */
#ifndef PROGRAM_TAG_H
#define PROGRAM_TAG_H
#include <ctype.h>
#include <stdio.h>
#include <string.h>

static void ptag_copy(char *dst, const char *src, int len) {   /* src cut to len bytes, NUL included */
    size_t n = strlen(src);
    if (n > (size_t)len - 1) n = (size_t)len - 1;
    memcpy(dst, src, n);
    dst[n] = 0;
}

static int ptag_eq(const char *a, size_t na, const char *b, size_t nb) {
    if (na != nb) return 0;
    for (size_t i = 0; i < na; i++) if (tolower((unsigned char)a[i]) != tolower((unsigned char)b[i])) return 0;
    return 1;
}

/* name (in/out, len bytes) gets the tag of category cat, if tags (the PROGRAM_TAGS string) has one. */
static void program_tag(const char *tags, const char *cat, char *name, int len) {
    size_t nc = strlen(cat);
    const char *t = NULL; size_t nt = 0;
    for (const char *p = tags; *p; ) {
        const char *eq = strchr(p, '='), *end = strchr(p, ';');
        if (!end) end = p + strlen(p);
        if (eq && eq < end && ptag_eq(p, (size_t)(eq - p), cat, nc)) { t = eq + 1; nt = (size_t)(end - t); break; }
        p = *end ? end + 1 : end;
    }
    if (!t || !nt || len <= 0) return;
    char src[256];
    snprintf(src, sizeof src, "%s", name);
    const char *rest = src, *sp = strchr(src, ' ');
    if (sp && isalnum((unsigned char)sp[1])) {
        size_t nw = (size_t)(sp - src);
        if (ptag_eq(src, nw, cat, nc) || (nc > 1 && tolower((unsigned char)cat[nc - 1]) == 's' && ptag_eq(src, nw, cat, nc - 1)))
            rest = sp + 1;
    }
    if (!strncmp(rest, t, nt) && rest[nt] == ' ') { ptag_copy(name, rest, len); return; }   /* already tagged */
    char full[300];
    int n = snprintf(full, sizeof full, "%.*s %s", (int)nt, t, rest);
    if (n >= len) {   /* too long for the host's buffer (VST2: 24 with the NUL): cut at the last whole word that fits */
        full[len - 1] = 0;
        char *cut = strrchr(full, ' ');
        if (cut && cut > full + nt) *cut = 0;
    }
    ptag_copy(name, full, len);
}
#endif
