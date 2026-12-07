/* Native-account ABI probe, intended only for the disposable NSS fixture. */
#define _GNU_SOURCE
#include <crypt.h>
#include <grp.h>
#include <pwd.h>
#include <shadow.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

static bool has_role(const char *name)
{
    struct passwd account, *user;
    struct group role, *group;
    char pw_buffer[2048], group_buffer[2048];
    gid_t groups[32];
    int count = (int)(sizeof(groups) / sizeof(groups[0]));
    if (getpwnam_r(name, &account, pw_buffer, sizeof(pw_buffer), &user) || !user ||
        user->pw_uid == 0 ||
        getgrnam_r("revival-admin", &role, group_buffer, sizeof(group_buffer), &group) || !group ||
        getgrouplist(name, user->pw_gid, groups, &count) < 0 || count <= 0)
        return false;

    for (int index = 0; index < count; ++index)
        if (groups[index] == group->gr_gid)
            return true;
    return false;
}

static bool active(const struct spwd *secret, long today)
{
    if (!secret->sp_pwdp ||
        (strncmp(secret->sp_pwdp, "$5$", 3) && strncmp(secret->sp_pwdp, "$6$", 3)) ||
        (secret->sp_expire >= 0 && today >= secret->sp_expire) ||
        secret->sp_lstchg == 0)
        return false;
    return secret->sp_lstchg <= 0 || secret->sp_max < 0 ||
           today - secret->sp_lstchg <= secret->sp_max;
}

static bool password_matches(const char *name, const char *password)
{
    struct spwd password_entry, *secret;
    char shadow_buffer[2048];
    time_t now = time(NULL);
    bool available = now >= 0 &&
                     getspnam_r(name, &password_entry, shadow_buffer, sizeof(shadow_buffer), &secret) == 0 &&
                     secret && active(secret, (long)(now / 86400));
    unsigned int differences = 1;
    if (available) {
        struct crypt_data data = {0};
        char *hashed = crypt_r(password, secret->sp_pwdp, &data);
        size_t size = strlen(secret->sp_pwdp);
        if (hashed && strlen(hashed) == size) {
            differences = 0;
            for (size_t index = 0; index < size; ++index)
                differences |= (unsigned char)(hashed[index] ^ secret->sp_pwdp[index]);
        }
        explicit_bzero(&data, sizeof(data));
    }
    explicit_bzero(shadow_buffer, sizeof(shadow_buffer));
    return differences == 0;
}

int main(int argc, char **argv)
{
    char password[130];
    if (argc != 2 || !getenv("REVIVAL_AUTH_TEST_FIXTURE") ||
        !fgets(password, sizeof(password), stdin))
        return 2;
    size_t length = strlen(password);
    bool ok = length && password[length - 1] == '\n';
    if (ok) {
        password[length - 1] = 0;
        ok = has_role(argv[1]) && password_matches(argv[1], password);
    }
    explicit_bzero(password, sizeof(password));
    if (ok) puts("fixture: accepted");
    return ok ? 0 : 1;
}
