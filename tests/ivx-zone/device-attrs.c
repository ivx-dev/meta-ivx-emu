/* The tests' look into a token: the attributes of one key pair, as PKCS#11 gives them.
 *
 *     device-attrs MODULE TOKEN LABEL PINFILE
 *
 * Logs in with the PIN in PINFILE and prints, for the private and the public objects of LABEL, how many there are and
 * their flags and CKA_ID (hex), then whether the private key's CKA_VALUE is given. It prints no PIN and no key.
 */
#include <dlfcn.h>
#include <stdio.h>
#include <string.h>
#include <p11-kit/pkcs11.h>

static CK_FUNCTION_LIST_PTR p;

static CK_ULONG find(CK_SESSION_HANDLE s, CK_OBJECT_CLASS cls, const char *label, CK_OBJECT_HANDLE *o)
{
    CK_ATTRIBUTE q[] = {{CKA_CLASS, &cls, sizeof cls}, {CKA_LABEL, (void *)label, strlen(label)}};
    CK_OBJECT_HANDLE all[4];
    CK_ULONG n = 0;
    p->C_FindObjectsInit(s, q, 2);
    p->C_FindObjects(s, all, 4, &n);
    p->C_FindObjectsFinal(s);
    if (n)
        *o = all[0];
    return n;
}

static void id_of(CK_SESSION_HANDLE s, CK_OBJECT_HANDLE o)
{
    unsigned char id[64];
    CK_ATTRIBUTE a = {CKA_ID, id, sizeof id};
    if (p->C_GetAttributeValue(s, o, &a, 1) != CKR_OK || a.ulValueLen == (CK_ULONG)-1) {
        printf(" id=");
        return;
    }
    printf(" id=");
    for (CK_ULONG i = 0; i < a.ulValueLen; i++)
        printf("%02x", id[i]);
}

int main(int argc, char **argv)
{
    if (argc != 5)
        return 2;
    char pin[64] = "";
    FILE *f = fopen(argv[4], "r");
    if (!f || !fgets(pin, sizeof pin, f)) {
        printf("no PIN file\n");
        return 1;
    }
    fclose(f);
    pin[strcspn(pin, "\r\n")] = 0;
    void *m = dlopen(argv[1], RTLD_NOW);
    if (!m) {
        printf("dlopen: %s\n", dlerror());
        return 1;
    }
    ((CK_C_GetFunctionList)dlsym(m, "C_GetFunctionList"))(&p);
    if (p->C_Initialize(NULL) != CKR_OK)
        return 1;
    CK_SLOT_ID slots[8];
    CK_ULONG n = 8, slot = (CK_ULONG)-1;
    p->C_GetSlotList(CK_TRUE, slots, &n);
    for (CK_ULONG i = 0; i < n; i++) {
        CK_TOKEN_INFO t;
        p->C_GetTokenInfo(slots[i], &t);
        size_t l = strlen(argv[2]);
        if (!memcmp(t.label, argv[2], l) && (l == 32 || t.label[l] == ' '))
            slot = slots[i];
    }
    if (slot == (CK_ULONG)-1) {
        printf("no token %s\n", argv[2]);
        return 1;
    }
    CK_SESSION_HANDLE s;
    p->C_OpenSession(slot, CKF_SERIAL_SESSION, NULL, NULL, &s);
    CK_RV rv = p->C_Login(s, CKU_USER, (CK_UTF8CHAR_PTR)pin, strlen(pin));
    memset(pin, 0, sizeof pin);
    if (rv != CKR_OK) {
        printf("login 0x%lx\n", (unsigned long)rv);
        return 1;
    }
    CK_OBJECT_HANDLE k = 0, pub = 0;
    CK_ULONG nk = find(s, CKO_PRIVATE_KEY, argv[3], &k), np = find(s, CKO_PUBLIC_KEY, argv[3], &pub);
    printf("private n=%lu", (unsigned long)nk);
    if (nk) {
        CK_BBOOL v[6] = {9, 9, 9, 9, 9, 9};
        CK_ATTRIBUTE a[] = {{CKA_PRIVATE, &v[0], 1}, {CKA_SENSITIVE, &v[1], 1}, {CKA_EXTRACTABLE, &v[2], 1},
                            {CKA_NEVER_EXTRACTABLE, &v[3], 1}, {CKA_LOCAL, &v[4], 1}, {CKA_SIGN, &v[5], 1}};
        p->C_GetAttributeValue(s, k, a, 6);
        printf(" private=%d sensitive=%d extractable=%d never_extractable=%d local=%d sign=%d", v[0], v[1], v[2], v[3],
               v[4], v[5]);
        id_of(s, k);
    }
    printf("\npublic n=%lu", (unsigned long)np);
    if (np)
        id_of(s, pub);
    printf("\n");
    if (nk) {
        unsigned char value[256];
        CK_ATTRIBUTE a = {CKA_VALUE, value, sizeof value};
        rv = p->C_GetAttributeValue(s, k, &a, 1);
        printf("value %s 0x%lx\n", rv == CKR_OK ? "GIVEN" : "refused", (unsigned long)rv);
        memset(value, 0, sizeof value);
    }
    p->C_Logout(s);
    p->C_Finalize(NULL);
    return 0;
}
