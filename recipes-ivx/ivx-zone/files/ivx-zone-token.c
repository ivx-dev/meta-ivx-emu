/* Initialise a new, empty SoftHSM2 store for one program, by PKCS#11 itself.
 *
 *     ivx-zone-token MODULE LABEL PINFILE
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

static CK_FUNCTION_LIST_PTR p;

static void no(const char *what, CK_RV rv)
{
    fprintf(stderr, "ivx-zone-token: %s answered 0x%lx\n", what, (unsigned long)rv);
    if (p)
        p->C_Finalize(NULL);
    exit(1);
}

#define CALL(f, ...) do { CK_RV rv_ = p->f(__VA_ARGS__); if (rv_ != CKR_OK) no(#f, rv_); } while (0)

int main(int argc, char **argv)
{
    if (argc != 4) {
        fprintf(stderr, "usage: ivx-zone-token MODULE LABEL PINFILE\n");
        return 2;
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
