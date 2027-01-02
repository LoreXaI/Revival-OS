#define _GNU_SOURCE
#include "config-protocol.h"
#include <arpa/inet.h>
#include <ctype.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <jansson.h>
#include <limits.h>
#include <openssl/sha.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>

#ifndef CONFIG_LIB
#define CONFIG_LIB "/usr/libexec/revival/config"
#endif
#ifndef CONFIG_STATE
#define CONFIG_STATE "/var/lib/revival-state"
#endif
#ifndef STATE_CHECK
#define STATE_CHECK "/usr/sbin/revival-state"
#endif
#ifndef BUSYBOX
#define BUSYBOX "/bin/busybox"
#endif
#ifndef STORAGE_ALERT_ACK
#define STORAGE_ALERT_ACK "/usr/libexec/revival/storage-alert-ack"
#endif
#ifndef STORAGE_EVENT
#define STORAGE_EVENT "/usr/libexec/revival/storage-event"
#endif
#ifndef SYSTEM_LOG
#define SYSTEM_LOG "/run/revival-log"
#endif

#define MAX_NATIVE 8192
#define MAX_RECORD 16384

static bool rpc;
static int directory = -1;
static int state = -1;

struct domain {
    const char *name;
    json_t *schema;
    json_t *observed;
    json_t *record;
    char adapter[PATH_MAX];
    char filename[CONFIG_DOMAIN_SIZE + 8];
    char fingerprint[65];
    char revision[65];
};

static void finish(int result, json_t *reply)
{
    char *encoded = json_dumps(reply, JSON_COMPACT | JSON_ENSURE_ASCII);
    if (!encoded || strlen(encoded) > CONFIG_MAX_REPLY) {
        puts("{\"error\":\"unavailable\",\"message\":\"Risposta oltre il limite.\"}");
        exit(rpc ? CONFIG_UNAVAILABLE : EXIT_FAILURE);
    }
    puts(encoded);
    if (fflush(stdout) != 0)
        exit(rpc ? CONFIG_UNAVAILABLE : EXIT_FAILURE);
    exit(rpc ? result : (result != CONFIG_OK));
}

static void reject(int result, const char *message)
{
    const char *names[] = {
        [CONFIG_INVALID] = "invalid", [CONFIG_CONFLICT] = "conflict",
        [CONFIG_UNAVAILABLE] = "unavailable", [CONFIG_NOT_FOUND] = "not_found",
    };
    finish(result, json_pack("{s:s,s:s}", "error", names[result], "message", message));
}

static const char *string(json_t *object, const char *key)
{
    return json_string_value(json_object_get(object, key));
}

static bool identifier(const char *value, char separator)
{
    if (!value || value[0] < 'a' || value[0] > 'z' || strlen(value) >= CONFIG_DOMAIN_SIZE)
        return false;
    return strspn(value, separator == '-' ? "abcdefghijklmnopqrstuvwxyz0123456789-"
                                         : "abcdefghijklmnopqrstuvwxyz0123456789_") == strlen(value);
}

static bool is_digest(const char *value)
{
    return value && strlen(value) == 64 && strspn(value, "0123456789abcdef") == 64;
}

static void digest_bytes(const char *data, size_t length, char out[65])
{
    unsigned char hash[SHA256_DIGEST_LENGTH];
    SHA256((const unsigned char *)data, length, hash);
    for (size_t index = 0; index < sizeof(hash); index++)
        snprintf(out + 2 * index, 3, "%02x", hash[index]);
}

static void digest(const char *data, char out[65])
{
    digest_bytes(data, strlen(data), out);
}

static bool write_all(int fd, const char *data, size_t length)
{
    while (length) {
        ssize_t written = write(fd, data, length);
        if (written < 0 && errno == EINTR)
            continue;
        if (written <= 0)
            return false;
        data += written;
        length -= (size_t)written;
    }
    return true;
}

static bool read_text(int fd, char *data, size_t size)
{
    size_t used = 0;
    while (used < size) {
        ssize_t count = read(fd, data + used, size - used);
        if (count < 0 && errno == EINTR)
            continue;
        if (count < 0)
            return false;
        if (count == 0) {
            data[used] = '\0';
            return memchr(data, '\0', used) == NULL;
        }
        used += (size_t)count;
    }
    return false;
}

static int execute(const char *path, const char *argument, const char *input,
                   char *output, size_t length, const char *expected)
{
    // A seekable, bounded-by-reader transfer avoids a pipe deadlock.
    int in = memfd_create("revival-config-input", MFD_CLOEXEC);
    int out = memfd_create("revival-config-output", MFD_CLOEXEC);
    if (in < 0 || out < 0 ||
        (input && (!write_all(in, input, strlen(input)) || lseek(in, 0, SEEK_SET) < 0)))
        reject(CONFIG_UNAVAILABLE, "Impossibile preparare il processo.");
    pid_t child = fork();
    if (child < 0)
        reject(CONFIG_UNAVAILABLE, "Impossibile avviare il processo.");
    if (child == 0) {
        if (dup2(in, STDIN_FILENO) < 0 || dup2(out, STDOUT_FILENO) < 0 ||
            dup2(out, STDERR_FILENO) < 0)
            _exit(126);
        char expected_env[128];
        snprintf(expected_env, sizeof(expected_env), "REVIVAL_CONFIG_EXPECTED_NATIVE=%s",
                 expected ? expected : "");
        char *const env[] = {"PATH=/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL=C", expected_env, NULL};
        // Apply covers stop, start, and a possible restoration and second start.
        char *limit = !strcmp(argument, "apply") ? "180" : "20";
        char *const args[] = {"busybox", "timeout", "-k", "2", limit,
                              (char *)path, (char *)argument, NULL};
        execve(BUSYBOX, args, env);
        _exit(127);
    }
    close(in);
    int status;
    pid_t waited;
    do {
        waited = waitpid(child, &status, 0);
    } while (waited < 0 && errno == EINTR);
    bool readable = lseek(out, 0, SEEK_SET) >= 0 && read_text(out, output, length);
    close(out);
    if (waited != child || !WIFEXITED(status) || !readable)
        return -1;
    return WEXITSTATUS(status);
}

static json_t *schema_for(const char *name)
{
    char path[PATH_MAX];
    snprintf(path, sizeof(path), CONFIG_LIB "/domains/%s.json", name);
    json_t *schema = json_load_file(path, JSON_REJECT_DUPLICATES, NULL);
    if (!string(schema, "title") || !json_is_array(json_object_get(schema, "fields")))
        reject(CONFIG_NOT_FOUND, "Dominio di configurazione assente.");
    return schema;
}

static json_t *catalog(void)
{
    struct dirent **entries = NULL;
    int count = scandir(CONFIG_LIB "/domains", &entries, NULL, alphasort);
    if (count < 0)
        reject(CONFIG_UNAVAILABLE, "Catalogo di configurazione non leggibile.");
    json_t *result = json_array();
    for (int index = 0; index < count; index++) {
        char *name = entries[index]->d_name;
        size_t length = strlen(name);
        if (length > 5 && !strcmp(name + length - 5, ".json")) {
            name[length - 5] = '\0';
            if (identifier(name, '-')) {
                json_auto_t *schema = schema_for(name);
                json_array_append_new(result, json_pack("{s:s,s:s}", "domain", name,
                                                        "title", string(schema, "title")));
            }
        }
        free(entries[index]);
    }
    free(entries);
    return json_pack("{s:o}", "domains", result);
}

static const char *scalar_type(json_t *field)
{
    const char *type = string(field, "type");
    return type ? type : "";
}

static bool valid_value(json_t *field, json_t *value)
{
    const char *type = scalar_type(field);
    if (!strcmp(type, "string")) {
        if (!json_is_string(value))
            return false;
        const char *text = json_string_value(value);
        json_t *max = json_object_get(field, "max_length");
        if (json_string_length(value) > (size_t)(max ? json_integer_value(max) : 256))
            return false;
        for (size_t index = 0; index < json_string_length(value); index++)
            if ((unsigned char)text[index] < 32 || text[index] == 127)
                return false;
    } else if (!strcmp(type, "integer")) {
        if (!json_is_integer(value))
            return false;
        json_t *min = json_object_get(field, "min");
        json_t *max = json_object_get(field, "max");
        if ((min && json_integer_value(value) < json_integer_value(min)) ||
            (max && json_integer_value(value) > json_integer_value(max)))
            return false;
    } else if (strcmp(type, "boolean") || !json_is_boolean(value)) {
        return false;
    }
    json_t *options = json_object_get(field, "options");
    if (!options)
        return true;
    size_t index;
    json_t *option;
    json_array_foreach(options, index, option)
        if (json_equal(option, value))
            return true;
    return false;
}

static json_t *parse_scalar(json_t *field, const char *value)
{
    if (!strcmp(scalar_type(field), "string"))
        return json_string(value);
    return json_loads(value, JSON_DECODE_ANY | JSON_REJECT_DUPLICATES, NULL);
}

static json_t *find_field(struct domain *domain, const char *key)
{
    size_t index;
    json_t *field;
    json_array_foreach(json_object_get(domain->schema, "fields"), index, field) {
        const char *name = string(field, "key");
        if (name && !strcmp(name, key))
            return field;
    }
    return NULL;
}

static bool valid_values(struct domain *domain, json_t *values)
{
    json_t *fields = json_object_get(domain->schema, "fields");
    if (!json_is_object(values) || json_object_size(values) != json_array_size(fields))
        return false;
    size_t index;
    json_t *field;
    json_array_foreach(fields, index, field) {
        const char *key = string(field, "key");
        if (!identifier(key, '_') || !valid_value(field, json_object_get(values, key)))
            return false;
    }
    return true;
}

/* Historic exports must match a complete schema revision. */
static bool restore_legacy_values(struct domain *domain, json_t *values)
{
    if (valid_values(domain, values))
        return true;
    int revisions = !strcmp(domain->name, "rtorrent") ? 3 :
                    (!strcmp(domain->name, "thermal") || !strcmp(domain->name, "samba")) ? 1 : 0;
    if (!revisions || !json_is_object(values))
        return false;

    json_t *fields = json_object_get(domain->schema, "fields");
    size_t index;
    json_t *field;
    for (int generation = 0; generation < revisions; ++generation) {
        size_t expected = 0;
        bool matches = true;
        json_array_foreach(fields, index, field) {
            const char *key = string(field, "key");
            if (!identifier(key, '_'))
                return false;
            json_t *value = json_object_get(values, key);
            json_t *fallback = json_object_get(field, "legacy_default");
            json_t *since = json_object_get(field, "legacy_since");
            int introduced = since ? (int)json_integer_value(since) : 1;
            if (fallback && introduced > generation) {
                if (value || !valid_value(field, fallback))
                    matches = false;
            } else {
                if (!valid_value(field, value))
                    matches = false;
                expected++;
            }
        }
        if (!matches || json_object_size(values) != expected)
            continue;
        json_array_foreach(fields, index, field) {
            const char *key = string(field, "key");
            if (!json_object_get(values, key) &&
                json_object_set(values, key, json_object_get(field, "legacy_default")) != 0)
                return false;
        }
        return valid_values(domain, values);
    }
    return false;
}

static bool observe(struct domain *domain)
{
    char result[MAX_NATIVE], computed[65];
    if (execute(domain->adapter, "read", NULL, result, sizeof(result), NULL) != 0)
        return false;
    digest(result, computed);
    json_auto_t *values = json_object();
    char native[65] = "";
    char *save;
    for (char *line = strtok_r(result, "\n", &save); line; line = strtok_r(NULL, "\n", &save)) {
        char *tab = strchr(line, '\t');
        if (!tab)
            return false;
        *tab++ = '\0';
        if (!strcmp(line, "@native")) {
            if (*native || !is_digest(tab))
                return false;
            memcpy(native, tab, sizeof(native));
            continue;
        }
        json_t *field = find_field(domain, line);
        if (!field || json_object_get(values, line))
            return false;
        json_auto_t *value = parse_scalar(field, tab);
        if (!valid_value(field, value) || json_object_set(values, line, value) != 0)
            return false;
    }
    if (!valid_values(domain, values))
        return false;
    json_decref(domain->observed);
    domain->observed = json_incref(values);
    memcpy(domain->fingerprint, *native ? native : computed, sizeof(computed));
    return true;
}

static void open_config(bool create)
{
    if (create && mkdirat(state, "config", 0700) < 0 && errno != EEXIST)
        reject(CONFIG_UNAVAILABLE, "Directory configurazione non disponibile.");
    directory = openat(state, "config", O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW);
    if (directory < 0 && errno == ENOENT && !create)
        return;
    struct stat info;
    if (directory < 0 || fstat(directory, &info) != 0 || info.st_uid != geteuid() ||
        (info.st_mode & 07777) != 0700)
        reject(CONFIG_UNAVAILABLE, "Directory di configurazione non valida.");
    if (create && fsync(state) != 0)
        reject(CONFIG_UNAVAILABLE, "Persistenza della directory non confermata.");
}

static void state_directory(void)
{
    char output[1024];
    if (execute(STATE_CHECK, "require", NULL, output, sizeof(output), NULL) != 0)
        reject(CONFIG_UNAVAILABLE, "Partizione di stato verificata non disponibile.");
    state = open(CONFIG_STATE, O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW);
    struct stat info;
    if (state < 0 || fstat(state, &info) != 0 || info.st_uid != geteuid() ||
        (info.st_mode & 07777) != 0700 || flock(state, LOCK_EX | LOCK_NB) != 0)
        reject(CONFIG_UNAVAILABLE, "Configurazione occupata o partizione di stato non valida.");
    open_config(false);
}

static bool drifted(struct domain *domain)
{
    return !is_digest(string(domain->record, "native")) ||
           strcmp(string(domain->record, "native"), domain->fingerprint) ||
           !json_equal(json_object_get(domain->record, "applied"), domain->observed);
}

static void refresh_revision(struct domain *domain)
{
    json_auto_t *token = json_pack("[O,s,O]", domain->record, domain->fingerprint, domain->observed);
    char *encoded = json_dumps(token, JSON_SORT_KEYS | JSON_COMPACT | JSON_ENSURE_ASCII);
    if (!encoded)
        reject(CONFIG_UNAVAILABLE, "Revisione non disponibile.");
    digest(encoded, domain->revision);
    free(encoded);
}

static void restore_rtorrent_cesa_default(struct domain *domain)
{
    json_t *record = domain->record;
    json_t *applied = json_object_get(record, "applied");
    if (strcmp(domain->name, "rtorrent") ||
        strcmp(string(record, "native"), domain->fingerprint) ||
        !json_is_null(json_object_get(record, "pending")) ||
        !json_is_false(json_object_get(applied, "cesa")) ||
        !json_is_true(json_object_get(domain->observed, "cesa")))
        return;

    /* A new image can change the default without changing the saved policy. */
    json_auto_t *updated = json_copy(applied);
    if (!updated || json_object_set_new(updated, "cesa", json_true()) != 0)
        reject(CONFIG_UNAVAILABLE, "Memoria insufficiente.");
    if (json_equal(updated, domain->observed)) {
        json_t *desired = json_object_get(record, "desired");
        bool inherit_default = json_equal(desired, applied);
        json_object_set(record, "applied", updated);
        if (inherit_default)
            json_object_set(record, "desired", updated);
    }
}

static void load(struct domain *domain)
{
    if (!identifier(domain->name, '-'))
        reject(CONFIG_INVALID, "Nome del dominio non valido.");
    domain->schema = schema_for(domain->name);
    snprintf(domain->adapter, sizeof(domain->adapter), CONFIG_LIB "/adapters/%s", domain->name);
    snprintf(domain->filename, sizeof(domain->filename), "%s.json", domain->name);
    if (!observe(domain))
        reject(CONFIG_UNAVAILABLE, "La configurazione nativa non è disponibile o non rispetta lo schema.");

    int fd = directory < 0 ? -1 : openat(directory, domain->filename,
                                         O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (directory < 0 || (fd < 0 && errno == ENOENT)) {
        domain->record = json_pack("{s:i,s:s,s:O,s:O,s:n,s:n}",
                                   "generation", 0, "native", domain->fingerprint,
                                   "applied", domain->observed, "desired", domain->observed,
                                   "previous", "pending");
    } else {
        struct stat info;
        char encoded[MAX_RECORD];
        if (fd < 0 || fstat(fd, &info) != 0 || !S_ISREG(info.st_mode) ||
            info.st_uid != geteuid() || info.st_nlink != 1 || (info.st_mode & 07777) != 0600 ||
            !read_text(fd, encoded, sizeof(encoded)))
            reject(CONFIG_UNAVAILABLE, "Stato persistente non valido.");
        close(fd);
        domain->record = json_loads(encoded, JSON_REJECT_DUPLICATES, NULL);
    }
    json_t *previous = json_object_get(domain->record, "previous");
    json_t *pending = json_object_get(domain->record, "pending");
    json_t *generation = json_object_get(domain->record, "generation");
    if (!is_digest(string(domain->record, "native")) || !json_is_integer(generation) ||
        json_integer_value(generation) < 0 ||
        !restore_legacy_values(domain, json_object_get(domain->record, "desired")) ||
        !restore_legacy_values(domain, json_object_get(domain->record, "applied")) ||
        (!json_is_null(previous) && !restore_legacy_values(domain, previous)) ||
        (!json_is_null(pending) && !restore_legacy_values(domain, pending)))
        reject(CONFIG_UNAVAILABLE, "Registro di configurazione incompatibile.");
    restore_rtorrent_cesa_default(domain);
    refresh_revision(domain);
}

static void persist(struct domain *domain)
{
    if (directory < 0)
        open_config(true);
    json_int_t generation = json_integer_value(json_object_get(domain->record, "generation"));
    if (generation >= LLONG_MAX)
        reject(CONFIG_UNAVAILABLE, "Registro delle revisioni esaurito.");
    json_object_set_new(domain->record, "generation", json_integer(generation + 1));
    char buffer[PATH_MAX];
    snprintf(buffer, sizeof(buffer), CONFIG_STATE "/config/.%s.XXXXXX", domain->name);
    int fd = mkostemp(buffer, O_CLOEXEC);
    if (fd < 0)
        reject(CONFIG_UNAVAILABLE, "Impossibile preparare il salvataggio.");
    bool written = json_dumpfd(domain->record, fd, JSON_COMPACT | JSON_ENSURE_ASCII) == 0 &&
                   fsync(fd) == 0;
    if (close(fd) < 0)
        written = false;
    const char *temporary = strrchr(buffer, '/') + 1;
    bool replaced = written && renameat(directory, temporary, directory, domain->filename) == 0;
    if (!replaced)
        unlinkat(directory, temporary, 0);
    if (!replaced || fsync(directory) != 0)
        reject(CONFIG_UNAVAILABLE, "Persistenza della revisione non confermata.");
    refresh_revision(domain);
}

static bool dirty(struct domain *domain)
{
    return !json_equal(json_object_get(domain->record, "desired"),
                       json_object_get(domain->record, "applied"));
}

static bool interrupted(struct domain *domain)
{
    return !json_is_null(json_object_get(domain->record, "pending"));
}

static json_t *view(struct domain *domain)
{
    bool drift = drifted(domain);
    bool pending = interrupted(domain);
    bool can_rollback = !pending && !drift &&
                        (dirty(domain) || !json_is_null(json_object_get(domain->record, "previous")));
    const char *description = string(domain->schema, "description");
    return json_pack("{s:s,s:s,s:s,s:s,s:O,s:O,s:O,s:b,s:b,s:b,s:b}",
                     "domain", domain->name, "title", string(domain->schema, "title"),
                     "description", description ? description : "",
                     "revision", domain->revision, "values", json_object_get(domain->record, "desired"),
                     "effective", domain->observed, "fields", json_object_get(domain->schema, "fields"),
                     "dirty", dirty(domain), "drift", drift, "pending", pending,
                     "can_rollback", can_rollback);
}

static char *tsv(struct domain *domain, json_t *values)
{
    char *result = NULL;
    size_t length;
    FILE *stream = open_memstream(&result, &length);
    if (!stream)
        reject(CONFIG_UNAVAILABLE, "Memoria insufficiente.");
    size_t index;
    json_t *field;
    json_array_foreach(json_object_get(domain->schema, "fields"), index, field) {
        const char *key = string(field, "key");
        json_t *value = json_object_get(values, key);
        char *scalar = NULL;
        const char *text = json_string_value(value);
        if (!text) {
            scalar = json_dumps(value, JSON_ENCODE_ANY | JSON_COMPACT);
            text = scalar;
        }
        if (!text || fprintf(stream, "%s\t%s\n", key, text) < 0)
            reject(CONFIG_UNAVAILABLE, "Impossibile serializzare la configurazione.");
        free(scalar);
    }
    if (fclose(stream) < 0)
        reject(CONFIG_UNAVAILABLE, "Impossibile serializzare la configurazione.");
    return result;
}

static void validate(struct domain *domain, json_t *values)
{
    if (!valid_values(domain, values))
        reject(CONFIG_INVALID, "Campi mancanti, sconosciuti oppure fuori dai limiti.");
    char output[MAX_NATIVE];
    char *input = tsv(domain, values);
    int status = execute(domain->adapter, "validate", input, output, sizeof(output), NULL);
    free(input);
    if (status == 2 && !strcmp(domain->name, "media") && !strcmp(output, "media_volume_unavailable\n"))
        reject(CONFIG_INVALID, "Il percorso del volume di Revival Media deve corrispondere a un punto di montaggio attivo.");
    if (status != 0)
        reject(status == 2 ? CONFIG_INVALID : CONFIG_UNAVAILABLE,
               status == 2 ? "Impostazioni incompatibili con la configurazione del servizio."
                           : "Verifica nativa non disponibile.");
}

static void apply(struct domain *domain, json_t *values)
{
    validate(domain, values);
    json_auto_t *target = json_incref(values);
    json_object_set(domain->record, "pending", target);
    persist(domain);
    char *input = tsv(domain, target);
    char output[MAX_NATIVE];
    int status = execute(domain->adapter, "apply", input, output, sizeof(output), domain->fingerprint);
    free(input);
    if (!observe(domain))
        reject(CONFIG_UNAVAILABLE, "Applicazione interrotta. Verificare lo stato nativo via SSH.");
    if (status != 0 || !json_equal(target, domain->observed)) {
        if (!drifted(domain)) {
            json_object_set_new(domain->record, "pending", json_null());
            persist(domain);
        }
        reject(CONFIG_UNAVAILABLE, "Applicazione non confermata. Consultare lo stato effettivo.");
    }
    if (syncfs(state) != 0)
        reject(CONFIG_UNAVAILABLE, "Sincronizzazione dello stato nativo non confermata.");
    json_object_set(domain->record, "previous", json_object_get(domain->record, "applied"));
    json_object_set(domain->record, "applied", target);
    json_object_set(domain->record, "desired", target);
    json_object_set_new(domain->record, "native", json_string(domain->fingerprint));
    json_object_set_new(domain->record, "pending", json_null());
    persist(domain);
}

static json_t *request_body(void)
{
    char input[CONFIG_MAX_BODY + 1];
    if (!read_text(STDIN_FILENO, input, sizeof(input)))
        reject(CONFIG_INVALID, "Corpo richiesta non valido.");
    json_t *body = json_loads(input, JSON_REJECT_DUPLICATES, NULL);
    if (!json_is_object(body))
        reject(CONFIG_INVALID, "Oggetto JSON richiesto.");
    return body;
}

static const char *operations[] = {
    [CONFIG_CATALOG] = "catalog", [CONFIG_GET] = "get",
    [CONFIG_VALIDATE] = "validate", [CONFIG_SAVE] = "save",
    [CONFIG_APPLY] = "apply", [CONFIG_ROLLBACK] = "rollback",
};

static void transact(struct domain *domain, int action, json_t *body)
{
    bool carries_values = action == CONFIG_VALIDATE || action == CONFIG_SAVE;
    const char *revision = string(body, "revision");
    if (json_object_size(body) != (carries_values ? 2 : 1) || !is_digest(revision) ||
        (carries_values && !json_is_object(json_object_get(body, "values"))))
        reject(CONFIG_INVALID, "Revisione e contenuto della richiesta non validi.");
    if (strcmp(revision, domain->revision))
        reject(CONFIG_CONFLICT, "Configurazione cambiata. Ricaricare prima di modificare.");
    if (interrupted(domain) || drifted(domain))
        reject(CONFIG_CONFLICT, "Divergenza nativa o applicazione interrotta. Verificare via SSH.");
    json_t *desired = json_object_get(domain->record, "desired");
    if (carries_values) {
        json_t *values = json_object_get(body, "values");
        validate(domain, values);
        if (action == CONFIG_SAVE && !json_equal(values, desired)) {
            json_object_set(domain->record, "desired", values);
            persist(domain);
        }
    } else if (action == CONFIG_APPLY && dirty(domain)) {
        apply(domain, desired);
    } else if (action == CONFIG_ROLLBACK) {
        if (dirty(domain)) {
            json_object_set(domain->record, "desired", json_object_get(domain->record, "applied"));
            persist(domain);
        } else {
            json_t *previous = json_object_get(domain->record, "previous");
            if (json_is_null(previous))
                reject(CONFIG_CONFLICT, "Nessuna configurazione precedente.");
            apply(domain, previous);
        }
    }
}

static void run_management_cli(const char *area, const char *action)
{
    bool network = !strcmp(area, "network");
    bool ssh_confirm = !strcmp(area, "remote") && !strcmp(action, "confirm");
    static const struct {
        const char *area;
        const char *path;
        const char *actions[9];
    } managers[] = {
        {"network", "/usr/libexec/revival/network-change", {"status", "trial", "confirm", "cancel", "reset"}},
        {"access", "/usr/sbin/revival-access", {"get", "create", "permission", "password", "revoke", "shares-get", "shares-set"}},
        {"accounts", "/usr/sbin/revival-accounts", {"get", "account-create", "account-password", "account-lock",
            "account-remove", "group-create", "group-members", "group-remove"}},
        {"remote", "/usr/libexec/revival/remote-access", {"status", "trial", "confirm", "cancel", "telnet-password"}},
        {"sftp", "/usr/sbin/revival-sftp-data", {"get", "save"}},
        {"power", "/usr/libexec/revival/power-action", {"status", "prepare", "reboot", "poweroff"}},
        {"storage-layout", "/usr/libexec/revival/storage-layout", {"status", "inspect", "plan", "commit"}},
    };
    const char *path = NULL;
    for (size_t index = 0; index < sizeof(managers) / sizeof(*managers); index++) {
        if (strcmp(managers[index].area, area))
            continue;
        for (const char *const *allowed = managers[index].actions; *allowed; allowed++)
            if (!strcmp(*allowed, action))
                path = managers[index].path;
        break;
    }
    if (!path)
        reject(CONFIG_INVALID, "Operazione amministrativa non riconosciuta.");

    char local[INET_ADDRSTRLEN];
    char port[6];
    char *argument = NULL, *extra_argument = NULL;
    if (network || ssh_confirm) {
        const char *connection = getenv("SSH_CONNECTION");
        struct in_addr ipv4;
        unsigned int peer_port = 0, local_port = 0;
        char peer[46], extra;
        bool observed = connection &&
            sscanf(connection, "%45s %u %15s %u %c", peer, &peer_port, local, &local_port, &extra) == 4 &&
            inet_pton(AF_INET, local, &ipv4) == 1 && local_port > 0 && local_port <= 65535;
        if (!strcmp(action, "confirm") && !observed)
            reject(CONFIG_INVALID, "Confermare dalla sessione SSH candidata.");
        if (ssh_confirm) {
            snprintf(port, sizeof(port), "%u", local_port);
            argument = "from-ssh";
            extra_argument = port;
        } else if (observed && strcmp(action, "reset")) {
            argument = local;
        }
    }
    char *const argv[] = {(char *)path, (char *)action, argument, extra_argument, NULL};
    char *const env[] = {"PATH=/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL=C", NULL};
    execve(path, argv, env);
    reject(CONFIG_UNAVAILABLE, "Componente amministrativo non disponibile.");
}

enum { LOG_EXCERPT = 3072, LOG_CURSOR = 96 };

static int open_log_directory(void)
{
    int fd = open(SYSTEM_LOG, O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW);
    struct stat info;
    if (fd < 0 || fstat(fd, &info) != 0 || info.st_uid != 0 || (info.st_mode & 0022))
        reject(CONFIG_UNAVAILABLE, "Registro di sistema non disponibile.");
    return fd;
}

static bool trusted_log_file(int fd, struct stat *info)
{
    return fd >= 0 && fstat(fd, info) == 0 && S_ISREG(info->st_mode) &&
           info->st_uid == 0 && info->st_nlink == 1 && !(info->st_mode & 0022);
}

static int open_system_log(int base, struct stat *info)
{
    int fd = openat(base, "messages", O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (!trusted_log_file(fd, info))
        reject(CONFIG_UNAVAILABLE, "Registro di sistema non disponibile.");
    return fd;
}

static bool log_cursor(int fd, const struct stat *info, off_t end, char cursor[LOG_CURSOR])
{
    char input[LOG_EXCERPT + LOG_CURSOR];
    int prefix = snprintf(input, LOG_CURSOR, "%ju:%ju:%ju:",
                          (uintmax_t)info->st_dev, (uintmax_t)info->st_ino, (uintmax_t)end);
    size_t size = end > LOG_EXCERPT ? LOG_EXCERPT : (size_t)end;
    if (!size || pread(fd, input + prefix, size, end - (off_t)size) != (ssize_t)size ||
        input[prefix + size - 1] != '\n')
        return false;
    char hash[65];
    digest_bytes(input, (size_t)prefix + size, hash);
    snprintf(cursor, LOG_CURSOR, "%ju:%s", (uintmax_t)end, hash);
    return true;
}

static uintmax_t log_cursor_offset(const char *cursor)
{
    if (!cursor || *cursor < '1' || *cursor > '9' || strlen(cursor) >= LOG_CURSOR)
        return 0;
    char *end;
    errno = 0;
    uintmax_t offset = strtoumax(cursor, &end, 10);
    return !errno && *end == ':' && is_digest(end + 1) ? offset : 0;
}

static off_t log_cursor_match(const char *cursor, int fd, const struct stat *info)
{
    uintmax_t offset = log_cursor_offset(cursor);
    char actual[LOG_CURSOR];
    return offset && offset <= (uintmax_t)info->st_size &&
           log_cursor(fd, info, (off_t)offset, actual) && !strcmp(cursor, actual) ? (off_t)offset : 0;
}

static off_t cleared_log_offset(int base, int fd, const struct stat *info)
{
    int marker = openat(base, "dashboard-cleared", O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (marker < 0)
        return 0;
    struct stat record;
    char cursor[LOG_CURSOR];
    bool readable = trusted_log_file(marker, &record) && (record.st_mode & 07777) == 0600 &&
                    read_text(marker, cursor, sizeof(cursor));
    close(marker);
    return readable ? log_cursor_match(cursor, fd, info) : 0;
}

static void log_clear_view(const char *cursor)
{
    json_auto_t *body = cursor ? NULL : request_body();
    if (body) {
        json_t *value = json_object_get(body, "cursor");
        cursor = json_string_value(value);
        if (json_object_size(body) != 1 || !cursor || json_string_length(value) != strlen(cursor))
            reject(CONFIG_INVALID, "Estratto del registro non valido.");
    }
    if (!log_cursor_offset(cursor))
        reject(CONFIG_INVALID, "Estratto del registro non valido.");
    int base = open_log_directory();
    if (flock(base, LOCK_EX | LOCK_NB) < 0)
        reject(CONFIG_UNAVAILABLE, "Registro di sistema occupato.");
    struct stat info;
    int fd = open_system_log(base, &info);
    off_t offset = log_cursor_match(cursor, fd, &info);
    if (!offset)
        reject(CONFIG_CONFLICT, "L’estratto del registro è cambiato. Rileggere i log.");
    if (offset > cleared_log_offset(base, fd, &info)) {
        char path[] = SYSTEM_LOG "/.dashboard-cleared.XXXXXX";
        int marker = mkostemp(path, O_CLOEXEC);
        if (marker < 0)
            reject(CONFIG_UNAVAILABLE, "Impossibile svuotare la vista dei log.");
        bool staged = write_all(marker, cursor, strlen(cursor));
        if (close(marker) < 0)
            staged = false;
        const char *name = strrchr(path, '/') + 1;
        if (!staged || renameat(base, name, base, "dashboard-cleared") < 0) {
            unlinkat(base, name, 0);
            reject(CONFIG_UNAVAILABLE, "Impossibile svuotare la vista dei log.");
        }
    }
    finish(CONFIG_OK, json_pack("{s:i,s:b}", "schema", 1, "cleared", true));
}

static void log_snapshot(bool dashboard)
{
    int base = open_log_directory();
    struct stat info;
    int fd = open_system_log(base, &info);
    off_t cleared = dashboard ? cleared_log_offset(base, fd, &info) : 0;
    char data[LOG_EXCERPT], cursor[LOG_CURSOR];
    off_t start = info.st_size - cleared > LOG_EXCERPT ? info.st_size - LOG_EXCERPT : cleared;
    ssize_t count = pread(fd, data, (size_t)(info.st_size - start), start);
    if (count < 0)
        reject(CONFIG_UNAVAILABLE, "Lettura del registro non riuscita.");
    if (dashboard) {
        while (count > 0 && data[count - 1] != '\n')
            count--;
    }
    bool has_cursor = dashboard && count > 0 && log_cursor(fd, &info, start + count, cursor);
    char *text = data;
    if (start > cleared && count > 0) {
        char *first_line = memchr(data, '\n', (size_t)count);
        if (first_line) {
            text = first_line + 1;
            count -= text - data;
        }
    }
    for (ssize_t index = 0; index < count; index++)
        if (((unsigned char)text[index] < 32 && text[index] != '\n' && text[index] != '\t') ||
            text[index] == 127)
            text[index] = '.';
    json_t *snapshot = json_stringn(text, (size_t)count);
    if (!snapshot) {
        for (ssize_t index = 0; index < count; index++)
            if ((unsigned char)text[index] > 127)
                text[index] = '.';
        snapshot = json_stringn(text, (size_t)count);
    }
    json_t *report = json_pack("{s:o,s:b}", "text", snapshot, "truncated", start > cleared);
    if (dashboard)
        json_object_set_new(report, "cursor", has_cursor && count > 0 ? json_string(cursor) : json_null());
    char *encoded = json_dumps(report, JSON_COMPACT);
    if (!encoded || strlen(encoded) > CONFIG_MAX_REPLY)
        reject(CONFIG_UNAVAILABLE, "Estratto del registro oltre il limite.");
    puts(encoded);
    exit(rpc ? CONFIG_OK : EXIT_SUCCESS);
}

static void storage_snapshot(const char *kind)
{
    const char *root = NULL;
    if (!strcmp(kind, "health"))
        root = "/run/revival-storage-health";
    else if (!strcmp(kind, "maintenance"))
        root = "/run/revival-storage-maintenance";
    else if (!strcmp(kind, "events"))
        root = "/run/revival-storage-events";
    else if (!strcmp(kind, "smart"))
        root = "/run/revival-smart-trends";
    else if (!strcmp(kind, "protection"))
        root = "/run/revival-storage-protection";
    if (!root)
        reject(CONFIG_INVALID, "Uso: revivalctl storage health|maintenance|events|smart|protection|acknowledge ID|clear-history REVISIONE");

    int base = open(root, O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW);
    struct stat info;
    if (base < 0 || fstat(base, &info) != 0 || info.st_uid != 0 ||
        (info.st_mode & 07777) != 0755)
        reject(CONFIG_UNAVAILABLE, "Campione storage non disponibile.");
    int fd = openat(base, "status.json", O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    const size_t limit = !strcmp(kind, "health") ? 24576 :
        !strcmp(kind, "maintenance") ? 16384 : CONFIG_MAX_REPLY;
    char data[limit + 1];
    if (fd < 0 || fstat(fd, &info) != 0 || !S_ISREG(info.st_mode) ||
        info.st_uid != 0 || info.st_nlink != 1 || (info.st_mode & 07777) != 0644 ||
        !read_text(fd, data, sizeof(data)))
        reject(CONFIG_UNAVAILABLE, "Campione storage non disponibile.");
    json_auto_t *value = json_loads(data, JSON_REJECT_DUPLICATES, NULL);
    if (json_integer_value(json_object_get(value, "schema")) != 1)
        reject(CONFIG_UNAVAILABLE, "Versione del campione storage non valida.");
    puts(data);
    exit(EXIT_SUCCESS);
}

static void storage_acknowledge(const char *id)
{
    json_auto_t *body = id ? NULL : request_body();
    if (body) {
        json_t *value = json_object_get(body, "id");
        if (json_object_size(body) != 1 || json_string_length(value) != 32)
            reject(CONFIG_INVALID, "Identificatore dell'avviso non valido.");
        id = json_string_value(value);
    }
    if (!id || strlen(id) != 32 || strspn(id, "0123456789abcdef") != 32)
        reject(CONFIG_INVALID, "Identificatore dell'avviso non valido.");
    char output[128];
    switch (execute(STORAGE_ALERT_ACK, id, NULL, output, sizeof(output), NULL)) {
    case 0:
        finish(CONFIG_OK, json_pack("{s:i,s:b}", "schema", 1, "acknowledged", true));
        break;
    case 3:
        reject(CONFIG_CONFLICT, "L'avviso è cambiato. Aggiornare lo stato.");
        break;
    default:
        reject(CONFIG_UNAVAILABLE, "Presa visione non disponibile.");
    }
}

static void storage_clear_history(const char *revision)
{
    json_auto_t *body = revision ? NULL : request_body();
    if (body) {
        json_t *value = json_object_get(body, "revision");
        if (json_object_size(body) != 1 || json_string_length(value) != 64)
            reject(CONFIG_INVALID, "Revisione del registro storage non valida.");
        revision = json_string_value(value);
    }
    if (!is_digest(revision))
        reject(CONFIG_INVALID, "Revisione del registro storage non valida.");
    char input[66], output[128];
    snprintf(input, sizeof(input), "%s\n", revision);
    switch (execute(STORAGE_EVENT, "clear-history", input, output, sizeof(output), NULL)) {
    case 0:
        finish(CONFIG_OK, json_pack("{s:i,s:b}", "schema", 1, "cleared", true));
        break;
    case 3:
        reject(CONFIG_CONFLICT, "Gli eventi storage sono cambiati. Aggiornare lo stato.");
        break;
    default:
        reject(CONFIG_UNAVAILABLE, "Svuotamento non disponibile. Verificare la partizione di stato.");
    }
}

int main(int argc, char **argv)
{
    rpc = argc >= 2 && !strcmp(argv[1], "--rpc");
    if (geteuid() != 0)
        reject(CONFIG_UNAVAILABLE, "Operazione riservata all'amministratore.");
    umask(077);
    if (argc == 2 && !strcmp(argv[1], "logs"))
        log_snapshot(false);
    if (rpc && argc == 3 && !strcmp(argv[2], "logs-view"))
        log_snapshot(true);
    if (rpc && argc == 3 && !strcmp(argv[2], "logs-clear-view"))
        log_clear_view(NULL);
    if (rpc && argc == 3 && !strcmp(argv[2], "storage-acknowledge"))
        storage_acknowledge(NULL);
    if (rpc && argc == 3 && !strcmp(argv[2], "storage-clear-history"))
        storage_clear_history(NULL);
    if (argc == 4 && !strcmp(argv[1], "storage") && !strcmp(argv[2], "acknowledge"))
        storage_acknowledge(argv[3]);
    if (argc == 4 && !strcmp(argv[1], "storage") && !strcmp(argv[2], "clear-history"))
        storage_clear_history(argv[3]);
    if (argc == 3 && !strcmp(argv[1], "storage"))
        storage_snapshot(argv[2]);
    if (argc >= 2 && (!strcmp(argv[1], "apps") || !strcmp(argv[1], "system-update") ||
                     !strcmp(argv[1], "amule") || !strcmp(argv[1], "media"))) {
        const char *path = !strcmp(argv[1], "amule") ? "/usr/sbin/revival-amule" :
                           !strcmp(argv[1], "media") ? "/usr/sbin/revival-media" :
                           !strcmp(argv[1], "apps") ? "/usr/sbin/revival-apps" : "/usr/sbin/revival-system-update";
        char *const env[] = {"PATH=/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL=C", NULL};
        argv[1] = (char *)path;
        execve(path, argv + 1, env);
        reject(CONFIG_UNAVAILABLE, "Comando amministrativo non disponibile.");
    }
    if (argc == 3 && (!strcmp(argv[1], "network") || !strcmp(argv[1], "access") ||
                      !strcmp(argv[1], "remote") || !strcmp(argv[1], "power") ||
                      !strcmp(argv[1], "storage-layout") || !strcmp(argv[1], "accounts") || !strcmp(argv[1], "sftp")))
        run_management_cli(argv[1], argv[2]);
    if (!rpc && (argc < 3 || strcmp(argv[1], "config")))
        reject(CONFIG_INVALID, "Uso: revivalctl config get|set|validate|save|apply|rollback|export|import|adopt");
    const char *command = argc >= 3 ? argv[2] : "";
    const char *name = argc >= 4 ? argv[3] : "";
    if ((!strcmp(command, "catalog") && argc == 3) ||
        (!rpc && !strcmp(command, "get") && argc == 3))
        finish(CONFIG_OK, catalog());
    char domain_key[CONFIG_DOMAIN_SIZE];
    const char *key = NULL;
    bool set = !rpc && !strcmp(command, "set") && argc == 5;
    if (set) {
        const char *period = strchr(name, '.');
        if (!period || (size_t)(period - name) >= sizeof(domain_key))
            reject(CONFIG_INVALID, "Indicare dominio.chiave.");
        memcpy(domain_key, name, (size_t)(period - name));
        domain_key[period - name] = '\0';
        name = domain_key;
        key = period + 1;
    } else if (argc != 4 && !(argc == 5 && !rpc &&
               (!strcmp(command, "adopt") || !strcmp(command, "import") ||
                !strcmp(command, "apply") || !strcmp(command, "rollback")))) {
        reject(CONFIG_INVALID, "Numero di argomenti errato.");
    }

    int action = 0;
    for (int index = CONFIG_GET; index < CONFIG_OPERATION_COUNT; index++)
        if (!strcmp(command, operations[index]))
            action = index;
    bool export = !rpc && !strcmp(command, "export");
    bool import = !rpc && !strcmp(command, "import") && argc == 5;
    bool adopt = !rpc && !strcmp(command, "adopt") && argc == 5;
    if (!action && !export && !import && !adopt && !set)
        reject(CONFIG_INVALID, "Operazione non riconosciuta.");
    state_directory();
    struct domain domain = {.name = name};
    load(&domain);
    if (action == CONFIG_GET)
        finish(CONFIG_OK, view(&domain));
    if (export)
        finish(CONFIG_OK, json_pack("{s:i,s:s,s:O}", "schema", 1, "domain", name,
                                    "values", json_object_get(domain.record, "desired")));
    if (adopt) {
        if (strcmp(argv[4], domain.revision))
            reject(CONFIG_CONFLICT, "Revisione obsoleta.");
        validate(&domain, domain.observed);
        json_object_set(domain.record, "desired", domain.observed);
        json_object_set(domain.record, "applied", domain.observed);
        json_object_set_new(domain.record, "native", json_string(domain.fingerprint));
        json_object_set_new(domain.record, "previous", json_null());
        json_object_set_new(domain.record, "pending", json_null());
        persist(&domain);
    } else if (set) {
        json_t *field = find_field(&domain, key);
        json_auto_t *value = field ? parse_scalar(field, argv[4]) : NULL;
        if (!value || !valid_value(field, value))
            reject(CONFIG_INVALID, "Chiave o valore non valido.");
        json_auto_t *values = json_deep_copy(json_object_get(domain.record, "desired"));
        json_object_set(values, key, value);
        json_auto_t *body = json_pack("{s:s,s:O}", "revision", domain.revision, "values", values);
        transact(&domain, CONFIG_SAVE, body);
    } else {
        json_auto_t *body = argc == 5 && !import
                            ? json_pack("{s:s}", "revision", argv[4]) : request_body();
        if (import) {
            const char *imported = string(body, "domain");
            if (json_object_size(body) != 3 || json_integer_value(json_object_get(body, "schema")) != 1 ||
                !imported || strcmp(imported, name) || !restore_legacy_values(&domain, json_object_get(body, "values")))
                reject(CONFIG_INVALID, "Esportazione incompatibile.");
            json_object_del(body, "schema");
            json_object_del(body, "domain");
            json_object_set_new(body, "revision", json_string(argv[4]));
            action = CONFIG_SAVE;
        }
        transact(&domain, action, body);
    }
    finish(CONFIG_OK, view(&domain));
}
