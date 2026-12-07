#define _GNU_SOURCE
#include <arpa/inet.h>
#include <fcntl.h>
#include <inttypes.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#include <openssl/pem.h>
#include <openssl/x509v3.h>

enum { bundle_limit = 32 * 1024, chain_limit = 8 };

static int no_password(char *buffer, int size, int writing, void *data)
{
    (void)buffer;
    (void)size;
    (void)writing;
    (void)data;
    return 0;
}

static bool covers(X509 *cert, const char *address, const char *alias, const char *hostname)
{
    unsigned flags = X509_CHECK_FLAG_NEVER_CHECK_SUBJECT;
    return X509_check_ip_asc(cert, address, 0) == 1 ||
           (*alias && X509_check_host(cert, alias, 0, flags, NULL) == 1) ||
           (*hostname && X509_check_host(cert, hostname, 0, flags, NULL) == 1);
}

static const char *validity(X509 *cert)
{
    int before = X509_cmp_current_time(X509_get0_notBefore(cert));
    int after = X509_cmp_current_time(X509_get0_notAfter(cert));
    if (!before || !after) return "invalid";
    if (before > 0) return "future";
    if (after < 0) return "expired";
    return "valid";
}

static bool server_identity(X509 *cert)
{
    int strength = 0;
    EVP_PKEY *key = X509_get0_pubkey(cert);
    return key && EVP_PKEY_security_bits(key) >= 112 && X509_check_ca(cert) == 0 &&
           X509_check_purpose(cert, X509_PURPOSE_SSL_SERVER, 0) == 1 &&
           X509_get_signature_info(cert, NULL, NULL, &strength, NULL) == 1 && strength >= 112;
}

static bool epoch(const ASN1_TIME *value, int64_t *seconds)
{
    ASN1_TIME *zero = ASN1_TIME_set(NULL, 0);
    int days, remainder;
    bool valid = zero && ASN1_TIME_diff(&days, &remainder, zero, value) == 1;
    ASN1_TIME_free(zero);
    if (valid) *seconds = (int64_t)days * 86400 + remainder;
    return valid;
}

static X509 *leaf(const char *path)
{
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0) return NULL;
    struct stat info;
    X509 *cert = NULL;
    FILE *file = NULL;
    if (fstat(fd, &info) == 0 && S_ISREG(info.st_mode) && info.st_size > 0 &&
        info.st_size <= bundle_limit)
        file = fdopen(fd, "r");
    if (file) {
        cert = PEM_read_X509(file, NULL, NULL, NULL);
        fclose(file);
    } else {
        close(fd);
    }
    return cert;
}

static bool describe(X509 *cert, const char *address, const char *alias, const char *hostname)
{
    unsigned char digest[32];
    unsigned int length;
    int64_t first, last;
    if (!cert || X509_digest(cert, EVP_sha256(), digest, &length) != 1 || length != sizeof(digest) ||
        !epoch(X509_get0_notBefore(cert), &first) || !epoch(X509_get0_notAfter(cert), &last))
        return false;
    const char *status = validity(cert);
    if (!strcmp(status, "valid") && (!server_identity(cert) || !covers(cert, address, alias, hostname)))
        status = "invalid";
    printf("{\"status\":\"%s\",\"not_before\":%" PRId64 ",\"not_after\":%" PRId64 ",\"sha256\":\"",
           status, first, last);
    for (size_t index = 0; index < sizeof(digest); ++index)
        printf("%02x", digest[index]);
    printf("\"}\n");
    return true;
}

static bool chained(X509 *certificates[], size_t count)
{
    for (size_t index = 1; index < count; ++index) {
        X509 *issuer = certificates[index];
        EVP_PKEY *key = X509_get0_pubkey(issuer);
        if (!key || EVP_PKEY_security_bits(key) < 112 || X509_check_ca(issuer) <= 0 ||
            strcmp(validity(issuer), "valid") ||
            X509_check_issued(issuer, certificates[index - 1]) != X509_V_OK ||
            X509_verify(certificates[index - 1], key) != 1)
            return false;
    }
    return true;
}

static bool receive(const char *path, const char *address, const char *alias, const char *hostname)
{
    unsigned char input[bundle_limit + 1];
    size_t size = fread(input, 1, sizeof(input), stdin);
    BIO *reader = NULL;
    STACK_OF(X509_INFO) *objects = NULL;
    X509 *certificates[chain_limit];
    EVP_PKEY *key = NULL;
    size_t count = 0;
    bool valid = false;
    if (!size || size > bundle_limit || ferror(stdin) || memchr(input, 0, size))
        goto clean;
    reader = BIO_new_mem_buf(input, (int)size);
    objects = reader ? PEM_X509_INFO_read_bio(reader, NULL, no_password, NULL) : NULL;
    if (!objects)
        goto clean;
    for (int index = 0; index < sk_X509_INFO_num(objects); ++index) {
        X509_INFO *object = sk_X509_INFO_value(objects, index);
        if (object->crl || object->enc_data || (!object->x509 && !object->x_pkey))
            goto clean;
        if (object->x509) {
            if (count == chain_limit) goto clean;
            certificates[count++] = object->x509;
        }
        if (object->x_pkey) {
            if (key || !object->x_pkey->dec_pkey) goto clean;
            key = object->x_pkey->dec_pkey;
        }
    }
    if (!count || !key || !server_identity(certificates[0]) ||
        strcmp(validity(certificates[0]), "valid") ||
        !covers(certificates[0], address, alias, hostname) ||
        X509_check_private_key(certificates[0], key) != 1 || !chained(certificates, count))
        goto clean;

    int fd = open(path, O_WRONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    struct stat info;
    if (fd < 0) goto clean;
    if (fstat(fd, &info) != 0 || !S_ISREG(info.st_mode) || info.st_uid != geteuid() ||
        info.st_nlink != 1 || (info.st_mode & 07777) != 0600 || info.st_size != 0) {
        close(fd);
        goto clean;
    }
    FILE *output = fdopen(fd, "w");
    if (!output) {
        close(fd);
        goto clean;
    }
    bool written = true;
    for (size_t index = 0; index < count && written; ++index)
        written = PEM_write_X509(output, certificates[index]) == 1;
    if (written)
        written = PEM_write_PrivateKey(output, key, NULL, NULL, 0, NULL, NULL) == 1 &&
                  fflush(output) == 0 && fstat(fd, &info) == 0 && info.st_size <= bundle_limit && fsync(fd) == 0;
    valid = fclose(output) == 0 && written;
clean:
    sk_X509_INFO_pop_free(objects, X509_INFO_free);
    BIO_free(reader);
    OPENSSL_cleanse(input, sizeof(input));
    return valid;
}

int main(int argc, char **argv)
{
    struct in_addr address;
    if (argc != 6 || inet_pton(AF_INET, argv[3], &address) != 1 ||
        strlen(argv[4]) > 253 || strlen(argv[5]) > 253)
        return 2;
    if (!strcmp(argv[1], "receive"))
        return receive(argv[2], argv[3], argv[4], argv[5]) ? 0 : 2;
    if (!strcmp(argv[1], "describe") || !strcmp(argv[1], "usable")) {
        X509 *cert = leaf(argv[2]);
        bool valid = !strcmp(argv[1], "describe") ? describe(cert, argv[3], argv[4], argv[5]) :
            cert && !strcmp(validity(cert), "valid") && server_identity(cert) &&
            covers(cert, argv[3], argv[4], argv[5]);
        X509_free(cert);
        return valid ? 0 : 2;
    }
    return 2;
}
