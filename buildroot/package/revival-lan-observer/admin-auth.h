#ifndef REVIVAL_ADMIN_AUTH_H
#define REVIVAL_ADMIN_AUTH_H

#include "admin-protocol.h"

#include <fcntl.h>
#include <stdbool.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#include <openssl/pem.h>
#include <openssl/x509.h>

static const char *variable(const char *name)
{
    const char *value = getenv(name);
    return value ? value : "";
}

static bool admin_certificate(void)
{
    const char *pem = variable("SSL_CLIENT_CERT");
    size_t pem_length = strlen(pem);
    if (geteuid() == 0 || strcmp(variable("SSL_CLIENT_VERIFY"), "SUCCESS") ||
        !pem_length || pem_length > 12288)
        return false;

    int file = open(ADMIN_PIN, O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (file < 0)
        return false;
    struct stat info;
    char pin[65];
    bool valid = fstat(file, &info) == 0 && S_ISREG(info.st_mode) && info.st_uid == 0 &&
                 info.st_nlink == 1 && (info.st_mode & 07777) == 0644 && info.st_size == 65 &&
                 read(file, pin, sizeof(pin)) == sizeof(pin) && pin[64] == '\n';
    close(file);
    if (!valid)
        return false;

    BIO *buffer = BIO_new_mem_buf(pem, (int)pem_length);
    X509 *certificate = buffer ? PEM_read_bio_X509(buffer, NULL, NULL, NULL) : NULL;
    unsigned char sha[EVP_MAX_MD_SIZE];
    unsigned int length;
    valid = certificate && X509_digest(certificate, EVP_sha256(), sha, &length) && length == 32;
    X509_free(certificate);
    BIO_free(buffer);
    if (!valid)
        return false;

    static const char hex[] = "0123456789abcdef";
    char fingerprint[64];
    for (size_t i = 0; i < 32; i++) {
        fingerprint[2 * i] = hex[sha[i] >> 4];
        fingerprint[2 * i + 1] = hex[sha[i] & 15];
    }
    return CRYPTO_memcmp(fingerprint, pin, sizeof(fingerprint)) == 0;
}

static inline bool admin_content_origin(const char *type)
{
    const char *host = variable("HTTP_HOST");
    const char *origin = variable("HTTP_ORIGIN");
    return *host && !strncmp(origin, "https://", 8) && !strcmp(origin + 8, host) &&
           !strcmp(variable("HTTP_X_REVIVAL_ADMIN"), "1") &&
           !strcmp(variable("CONTENT_TYPE"), type);
}

static inline bool admin_json_origin(void)
{
    return admin_content_origin("application/json");
}

#endif
