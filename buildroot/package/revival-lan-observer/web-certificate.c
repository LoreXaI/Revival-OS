#define _GNU_SOURCE
#include <arpa/inet.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/random.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#include <openssl/pem.h>
#include <openssl/rand.h>
#include <openssl/x509v3.h>

#define ALIAS_SIZE 27

static bool add_extension(X509 *cert, X509V3_CTX *context, int nid, const char *value)
{
    X509_EXTENSION *extension = X509V3_EXT_conf_nid(NULL, context, nid, value);
    bool valid = extension && X509_add_ext(cert, extension, -1) == 1;
    X509_EXTENSION_free(extension);
    return valid;
}

static bool finish(FILE *file, bool valid)
{
    if (fflush(file) != 0 || fsync(fileno(file)) != 0)
        valid = false;
    return fclose(file) == 0 && valid;
}

static X509 *certificate(const char *name, const char *san, EVP_PKEY *key, X509 *issuer, EVP_PKEY *signer)
{
    unsigned char serial[16];
    if (RAND_bytes(serial, sizeof(serial)) != 1)
        return NULL;
    serial[0] = (serial[0] & 0x7f) | 1;
    BIGNUM *number = BN_bin2bn(serial, sizeof(serial), NULL);
    X509 *cert = X509_new();
    X509_NAME *subject = cert ? X509_get_subject_name(cert) : NULL;
    bool valid = number && key && signer && subject && X509_set_version(cert, 2) == 1 &&
                 BN_to_ASN1_INTEGER(number, X509_get_serialNumber(cert)) &&
                 X509_gmtime_adj(X509_getm_notBefore(cert), -60) &&
                 X509_gmtime_adj(X509_getm_notAfter(cert), (san ? 365L : 3650L) * 86400) &&
                 X509_set_pubkey(cert, key) == 1 &&
                 X509_NAME_add_entry_by_txt(subject, "CN", MBSTRING_ASC,
                                            (const unsigned char *)name, -1, -1, 0) == 1 &&
                 X509_set_issuer_name(cert, issuer ? X509_get_subject_name(issuer) : subject) == 1;
    BN_free(number);
    X509V3_CTX extensions;
    if (valid) {
        X509V3_set_ctx(&extensions, issuer ? issuer : cert, cert, NULL, NULL, 0);
        valid = add_extension(cert, &extensions, NID_subject_key_identifier, "hash");
    }
    if (valid && san) {
        valid = add_extension(cert, &extensions, NID_subject_alt_name, san) &&
                add_extension(cert, &extensions, NID_basic_constraints, "critical,CA:FALSE") &&
                add_extension(cert, &extensions, NID_key_usage, "critical,digitalSignature") &&
                add_extension(cert, &extensions, NID_ext_key_usage, "serverAuth");
        if (valid && issuer) {
            const char *identifier = X509_get_ext_by_NID(issuer, NID_subject_key_identifier, -1) >= 0
                ? "keyid:always" : "issuer:always";
            valid = add_extension(cert, &extensions, NID_authority_key_identifier, identifier);
        }
    } else if (valid) {
        valid = add_extension(cert, &extensions, NID_basic_constraints, "critical,CA:TRUE,pathlen:0") &&
                add_extension(cert, &extensions, NID_key_usage, "critical,keyCertSign,cRLSign");
    }
    if (valid && X509_sign(cert, signer, EVP_sha256()) > 0)
        return cert;
    X509_free(cert);
    return NULL;
}

static bool write_key(const char *path, EVP_PKEY *key)
{
    FILE *file = fopen(path, "wx");
    return file && finish(file, PEM_write_PrivateKey(file, key, NULL, NULL, 0, NULL, NULL) == 1);
}

static bool write_certificate(const char *path, X509 *cert)
{
    FILE *file = fopen(path, "wx");
    return file && finish(file, PEM_write_X509(file, cert) == 1);
}

static EVP_PKEY *read_key(const char *path)
{
    FILE *file = fopen(path, "r");
    EVP_PKEY *key = file ? PEM_read_PrivateKey(file, NULL, NULL, NULL) : NULL;
    if (file)
        fclose(file);
    return key;
}

static X509 *read_certificate(const char *path)
{
    FILE *file = fopen(path, "r");
    X509 *cert = file ? PEM_read_X509(file, NULL, NULL, NULL) : NULL;
    if (file)
        fclose(file);
    return cert;
}

static bool identity_active(X509 *cert, EVP_PKEY *key, long remaining)
{
    time_t until = time(NULL);
    if (until < 0)
        return false;
    until += remaining;
    return cert && key && X509_check_private_key(cert, key) == 1 &&
           X509_cmp_current_time(X509_get0_notBefore(cert)) < 0 &&
           X509_cmp_time(X509_get0_notAfter(cert), &until) > 0;
}

static bool create(const char *address)
{
    char san[32];
    snprintf(san, sizeof(san), "IP:%s", address);
    EVP_PKEY *key = EVP_EC_gen("prime256v1");
    X509 *cert = certificate(address, san, key, NULL, key);
    bool valid = cert && write_key("server.key", key) && write_certificate("server.crt", cert);
    X509_free(cert);
    EVP_PKEY_free(key);
    return valid;
}

static bool verify(const char *address)
{
    X509 *cert = read_certificate("server.crt");
    EVP_PKEY *key = read_key("server.key");
    bool valid = identity_active(cert, key, 0) && X509_check_ip_asc(cert, address, 0) == 1;
    X509_free(cert);
    EVP_PKEY_free(key);
    return valid;
}

static bool hostname_label(const char *label)
{
    size_t length = strlen(label);
    return length > 0 && length <= 63 && label[0] != '-' && label[length - 1] != '-' &&
           strspn(label, "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-") == length;
}

static bool device_alias(X509 *issuer, char alias[ALIAS_SIZE])
{
    unsigned char digest[32];
    unsigned int length;
    return X509_digest(issuer, EVP_sha256(), digest, &length) == 1 && length == sizeof(digest) &&
           snprintf(alias, ALIAS_SIZE, "revival-%02x%02x%02x%02x%02x%02x.local",
                    digest[0], digest[1], digest[2], digest[3], digest[4], digest[5]) == ALIAS_SIZE - 1;
}

static bool stored_alias(const char *alias, bool initial)
{
    bool valid;
    if (initial) {
        FILE *file = fopen("hostname", "wx");
        return file && finish(file, fprintf(file, "%s\n", alias) > 0);
    }
    char text[ALIAS_SIZE + 1];
    FILE *file = fopen("hostname", "r");
    valid = file && fread(text, 1, sizeof(text), file) == ALIAS_SIZE &&
            !memcmp(text, alias, ALIAS_SIZE - 1) && text[ALIAS_SIZE - 1] == '\n';
    if (file)
        fclose(file);
    return valid;
}

static X509 *endpoint_leaf(X509 *issuer, EVP_PKEY *signer, EVP_PKEY *key,
                           const char *alias, const char *address, const char *label)
{
    char system[70] = "", san[160];
    if (hostname_label(label))
        snprintf(system, sizeof(system), "%s.local", label);
    snprintf(san, sizeof(san), "IP:%s,DNS:%s%s%s", address, alias, *system ? ",DNS:" : "", system);
    return certificate(alias, san, key, issuer, signer);
}

static bool candidate(const char *address, const char *label)
{
    char alias[ALIAS_SIZE];
    EVP_PKEY *signer = read_key("device-ca.key");
    EVP_PKEY *key = read_key("server.key");
    X509 *issuer = read_certificate("device-ca.crt");
    X509 *leaf = key && identity_active(issuer, signer, 0) && X509_check_ca(issuer) > 0 &&
                 device_alias(issuer, alias) && stored_alias(alias, false) ?
                 endpoint_leaf(issuer, signer, key, alias, address, label) : NULL;
    bool valid = leaf && PEM_write_X509(stdout, leaf) == 1 && fflush(stdout) == 0;
    X509_free(leaf);
    X509_free(issuer);
    EVP_PKEY_free(key);
    EVP_PKEY_free(signer);
    return valid;
}

static bool update_leaf(X509 *issuer, EVP_PKEY *signer, EVP_PKEY *key,
                        const char *alias, const char *address, const char *label, bool force)
{
    char system[70] = "";
    if (hostname_label(label))
        snprintf(system, sizeof(system), "%s.local", label);
    X509 *current = read_certificate("server.crt");
    bool valid = identity_active(current, key, 7L * 86400) &&
                 X509_check_issued(issuer, current) == X509_V_OK && X509_verify(current, signer) == 1 &&
                 X509_check_ip_asc(current, address, 0) == 1 &&
                 X509_check_host(current, alias, 0, X509_CHECK_FLAG_NEVER_CHECK_SUBJECT, NULL) == 1 &&
                 (!*system || X509_check_host(current, system, 0, X509_CHECK_FLAG_NEVER_CHECK_SUBJECT, NULL) == 1);
    X509_free(current);
    if (valid && !force)
        return true;

    X509 *leaf = endpoint_leaf(issuer, signer, key, alias, address, label);
    char path[] = ".web-leaf.XXXXXX";
    int descriptor = leaf ? mkstemp(path) : -1;
    if (descriptor >= 0) {
        FILE *file = fdopen(descriptor, "w");
        if (file)
            valid = finish(file, PEM_write_X509(file, leaf) == 1) && rename(path, "server.crt") == 0;
        else
            close(descriptor);
        if (!valid)
            unlink(path);
    }
    X509_free(leaf);
    return valid;
}

static bool automatic(const char *address, const char *label, bool initial, bool force)
{
    char alias[ALIAS_SIZE];
    EVP_PKEY *signer = initial ? EVP_EC_gen("prime256v1") : read_key("device-ca.key");
    EVP_PKEY *key = initial ? EVP_EC_gen("prime256v1") : read_key("server.key");
    X509 *issuer = initial ? certificate("Revival OS Device CA", NULL, signer, NULL, signer) :
                             read_certificate("device-ca.crt");
    bool valid = key && identity_active(issuer, signer, 0) && X509_check_ca(issuer) > 0 &&
                 device_alias(issuer, alias) && stored_alias(alias, initial);
    if (valid && initial)
        valid = write_key("device-ca.key", signer) && write_certificate("device-ca.crt", issuer) &&
                write_key("server.key", key);
    if (valid)
        valid = update_leaf(issuer, signer, key, alias, address, label, force);
    X509_free(issuer);
    EVP_PKEY_free(key);
    EVP_PKEY_free(signer);
    return valid;
}

int main(int argc, char **argv)
{
    struct in_addr address;
    if ((argc != 4 && argc != 5) || geteuid() != 0 || inet_pton(AF_INET, argv[3], &address) != 1 ||
        chdir(argv[2]) < 0)
        return 2;
    umask(077);
    if (argc == 4 && !strcmp(argv[1], "verify"))
        return verify(argv[3]) ? 0 : 1;
    unsigned char seed_probe;
    if (getrandom(&seed_probe, 1, GRND_NONBLOCK) != 1)
        return 1;
    if (argc == 4 && !strcmp(argv[1], "create"))
        return create(argv[3]) ? 0 : 1;
    if (argc == 5 && !strcmp(argv[1], "candidate"))
        return candidate(argv[3], argv[4]) ? 0 : 1;
    if (argc == 5 && !strcmp(argv[1], "auto-create"))
        return automatic(argv[3], argv[4], true, false) ? 0 : 1;
    if (argc == 5 && !strcmp(argv[1], "auto-renew"))
        return automatic(argv[3], argv[4], false, false) ? 0 : 1;
    if (argc == 5 && !strcmp(argv[1], "auto-force-renew"))
        return automatic(argv[3], argv[4], false, true) ? 0 : 1;
    return 2;
}
