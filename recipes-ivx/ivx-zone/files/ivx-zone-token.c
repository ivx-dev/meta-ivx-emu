/* Initialise a new, empty SoftHSM2 store for one program, by PKCS#11 itself.
 *
 *     ivx-zone-token MODULE LABEL PINFILE
 *     ivx-zone-token MODULE LABEL PINFILE KEYFILE
 *
 * The second form initialises nothing: it puts the EC P-256 private key in KEYFILE (PEM, the named far path's key
 * from a pack) into the store's token as the key pair "device": private, sensitive, never to be extracted, one fresh
 * CKA_ID for both halves (pkcs11-provider pairs them by it). The token says it was not made there (CKA_LOCAL false,
 * CKA_NEVER_EXTRACTABLE false). It refuses a token that has a "device" already, and any key but EC P-256.
 *
 * The user PIN is read from PINFILE (root 0400, written by ivx-zone). The security officer's PIN is drawn here from
 * the kernel's random source and forgotten, so the store is never initialised again. softhsm2-util wants both PINs
 * on its command line or a terminal: a command line is readable by every user of the unit, and ivx-unit (which comes
 * first, for the device id) may fetch its pack over the network, so ivx-zone cannot run before other users do.
 * It refuses a store that has a token already. It prints no PIN.
 */
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/random.h>
#include <sys/stat.h>
#include <p11-kit/pkcs11.h>
#include <openssl/bn.h>
#include <openssl/crypto.h>
#include <openssl/core_names.h>
#include <openssl/evp.h>
#include <openssl/pem.h>

static CK_FUNCTION_LIST_PTR p;

static void no(const char *what, CK_RV rv)
{
    fprintf(stderr, "ivx-zone-token: %s answered 0x%lx\n", what, (unsigned long)rv);
    if (p)
        p->C_Finalize(NULL);
    exit(1);
}

#define CALL(f, ...) do { CK_RV rv_ = p->f(__VA_ARGS__); if (rv_ != CKR_OK) no(#f, rv_); } while (0)

/* The far key into the token: see the head of this file. The session is logged in as the user. */
static int import_device(CK_SESSION_HANDLE s, const char *keyfile)
{
    static CK_BYTE p256[] = {0x06, 0x08, 0x2a, 0x86, 0x48, 0xce, 0x3d, 0x03, 0x01, 0x07};
    CK_OBJECT_CLASS prv = CKO_PRIVATE_KEY, pub = CKO_PUBLIC_KEY;
    CK_KEY_TYPE ec = CKK_EC;
    CK_BBOOL yes = CK_TRUE, no_ = CK_FALSE;
    char label[] = "device";
    unsigned char id[16], d[32], point[65], der[67];
    size_t plen = 0;
    char group[32] = "";
    int ok = 0;

    CK_ATTRIBUTE q[] = {{CKA_LABEL, label, 6}};
    CK_OBJECT_HANDLE o;
    CK_ULONG n = 0;
    p->C_FindObjectsInit(s, q, 1);
    p->C_FindObjects(s, &o, 1, &n);
    p->C_FindObjectsFinal(s);
    if (n) {
        fprintf(stderr, "ivx-zone-token: the token has a key \"device\" already: nothing is imported\n");
        return 0;
    }
    FILE *f = fopen(keyfile, "r");
    EVP_PKEY *k = f ? PEM_read_PrivateKey(f, NULL, NULL, NULL) : NULL;
    if (f)
        fclose(f);
    BIGNUM *bn = NULL;
    if (!k) {
        fprintf(stderr, "ivx-zone-token: the key cannot be read\n");
        return 0;
    }
    if (!EVP_PKEY_is_a(k, "EC") || !EVP_PKEY_get_utf8_string_param(k, OSSL_PKEY_PARAM_GROUP_NAME, group, sizeof group, NULL)
        || strcmp(group, "prime256v1")) {
        fprintf(stderr, "ivx-zone-token: the key is not EC P-256\n");
        goto out;
    }
    if (!EVP_PKEY_get_bn_param(k, OSSL_PKEY_PARAM_PRIV_KEY, &bn) || BN_bn2binpad(bn, d, sizeof d) != (int)sizeof d
        || !EVP_PKEY_get_octet_string_param(k, OSSL_PKEY_PARAM_PUB_KEY, point, sizeof point, &plen) || plen != sizeof point
        || point[0] != 0x04) {
        fprintf(stderr, "ivx-zone-token: the key's numbers cannot be read\n");
        goto out;
    }
    if (getrandom(id, sizeof id, 0) != (ssize_t)sizeof id) {
        fprintf(stderr, "ivx-zone-token: no random bytes for the key's id\n");
        goto out;
    }
    der[0] = 0x04;      /* CKA_EC_POINT is the point as a DER OCTET STRING */
    der[1] = sizeof point;
    memcpy(der + 2, point, sizeof point);
    CK_ATTRIBUTE ta[] = {{CKA_CLASS, &prv, sizeof prv}, {CKA_KEY_TYPE, &ec, sizeof ec}, {CKA_TOKEN, &yes, 1},
                         {CKA_PRIVATE, &yes, 1}, {CKA_SENSITIVE, &yes, 1}, {CKA_EXTRACTABLE, &no_, 1}, {CKA_SIGN, &yes, 1},
                         {CKA_LABEL, label, 6}, {CKA_ID, id, sizeof id}, {CKA_EC_PARAMS, p256, sizeof p256},
                         {CKA_VALUE, d, sizeof d}};
    CK_ATTRIBUTE tb[] = {{CKA_CLASS, &pub, sizeof pub}, {CKA_KEY_TYPE, &ec, sizeof ec}, {CKA_TOKEN, &yes, 1},
                         {CKA_PRIVATE, &no_, 1}, {CKA_VERIFY, &yes, 1}, {CKA_LABEL, label, 6}, {CKA_ID, id, sizeof id},
                         {CKA_EC_PARAMS, p256, sizeof p256}, {CKA_EC_POINT, der, sizeof der}};
    CK_OBJECT_HANDLE hk, hp;
    CK_RV rv = p->C_CreateObject(s, ta, sizeof ta / sizeof *ta, &hk);
    if (rv != CKR_OK) {
        fprintf(stderr, "ivx-zone-token: C_CreateObject (the private key) answered 0x%lx\n", (unsigned long)rv);
        goto out;
    }
    rv = p->C_CreateObject(s, tb, sizeof tb / sizeof *tb, &hp);
    if (rv != CKR_OK) {
        fprintf(stderr, "ivx-zone-token: C_CreateObject (the public half) answered 0x%lx\n", (unsigned long)rv);
        p->C_DestroyObject(s, hk);
        goto out;
    }
    ok = 1;
out:
    explicit_bzero(d, sizeof d);
    BN_clear_free(bn);
    EVP_PKEY_free(k);
    return ok;
}

int main(int argc, char **argv)
{
    if (argc != 4 && argc != 5) {
        fprintf(stderr, "usage: ivx-zone-token MODULE LABEL PINFILE [KEYFILE]\n");
        return 2;
    }
    /* libcrypto reads the far key only: no configuration, so no provider of OPENSSL_CONF brings the engine in a second time
     * (pkcs11-provider would load the module that this program holds itself, and both wait on its lock) */
    if (!OPENSSL_init_crypto(OPENSSL_INIT_NO_LOAD_CONFIG, NULL)) {
        fprintf(stderr, "ivx-zone-token: libcrypto does not start\n");
        return 1;
    }
    umask(077);
    unsigned char pin[64], so[33], label[32], raw[16];
    FILE *f = fopen(argv[3], "r");
    if (!f || !fgets((char *)pin, sizeof pin, f)) {
        fprintf(stderr, "ivx-zone-token: the PIN file cannot be read\n");
        return 1;
    }
    fclose(f);
    size_t pinlen = strcspn((char *)pin, "\r\n");
    if (pinlen < 16 || pinlen > 32) {
        fprintf(stderr, "ivx-zone-token: the PIN is not of 16 to 32 characters\n");
        return 1;
    }
    if (getrandom(raw, sizeof raw, 0) != (ssize_t)sizeof raw) {
        fprintf(stderr, "ivx-zone-token: no random bytes for the officer's PIN\n");
        return 1;
    }
    for (size_t i = 0; i < sizeof raw; i++)
        snprintf((char *)so + 2 * i, 3, "%02x", raw[i]);
    explicit_bzero(raw, sizeof raw);
    memset(label, ' ', sizeof label);
    memcpy(label, argv[2], strnlen(argv[2], sizeof label));

    void *m = dlopen(argv[1], RTLD_NOW | RTLD_LOCAL);
    if (!m) {
        fprintf(stderr, "ivx-zone-token: %s\n", dlerror());
        return 1;
    }
    CK_C_GetFunctionList get = (CK_C_GetFunctionList)dlsym(m, "C_GetFunctionList");
    if (!get || get(&p) != CKR_OK || !p) {
        fprintf(stderr, "ivx-zone-token: %s is no PKCS#11 module\n", argv[1]);
        return 1;
    }
    CALL(C_Initialize, NULL);
    CK_ULONG n = 0;
    CALL(C_GetSlotList, CK_FALSE, NULL, &n);
    CK_SLOT_ID *slots = calloc(n ? n : 1, sizeof *slots);
    CALL(C_GetSlotList, CK_FALSE, slots, &n);
    CK_SLOT_ID slot = 0;
    CK_ULONG free_slots = 0;
    if (argc == 5) {
        for (CK_ULONG i = 0; i < n; i++) {
            CK_TOKEN_INFO info;
            CALL(C_GetTokenInfo, slots[i], &info);
            if ((info.flags & CKF_TOKEN_INITIALIZED) && !memcmp(info.label, label, sizeof label)) {
                CK_SESSION_HANDLE s;
                CALL(C_OpenSession, slots[i], CKF_SERIAL_SESSION | CKF_RW_SESSION, NULL, NULL, &s);
                CALL(C_Login, s, CKU_USER, pin, pinlen);
                explicit_bzero(pin, sizeof pin);
                explicit_bzero(so, sizeof so);      /* drawn above for an initialisation that this form does not do */
                int ok = import_device(s, argv[4]);
                p->C_Logout(s);
                p->C_CloseSession(s);
                p->C_Finalize(NULL);
                return ok ? 0 : 1;
            }
        }
        fprintf(stderr, "ivx-zone-token: no token %s in this store\n", argv[2]);
        p->C_Finalize(NULL);
        return 1;
    }
    for (CK_ULONG i = 0; i < n; i++) {
        CK_TOKEN_INFO info;
        CALL(C_GetTokenInfo, slots[i], &info);
        if (info.flags & CKF_TOKEN_INITIALIZED) {
            fprintf(stderr, "ivx-zone-token: this store has a token already: it is not initialised again\n");
            p->C_Finalize(NULL);
            return 1;
        }
        slot = slots[i];
        free_slots++;
    }
    if (free_slots != 1) {
        fprintf(stderr, "ivx-zone-token: %lu free slots, not one\n", (unsigned long)free_slots);
        p->C_Finalize(NULL);
        return 1;
    }
    CK_SESSION_HANDLE s;
    CALL(C_InitToken, slot, so, 32, label);
    /* the initialised token keeps its slot in this process; SoftHSM numbers it anew only for the next one */
    CALL(C_OpenSession, slot, CKF_SERIAL_SESSION | CKF_RW_SESSION, NULL, NULL, &s);
    CALL(C_Login, s, CKU_SO, so, 32);
    CALL(C_InitPIN, s, pin, pinlen);
    CALL(C_Logout, s);
    CALL(C_CloseSession, s);
    explicit_bzero(so, sizeof so);
    explicit_bzero(pin, sizeof pin);
    p->C_Finalize(NULL);
    return 0;
}
