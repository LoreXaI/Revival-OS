#ifndef REVIVAL_FILE_OPERATIONS_H
#define REVIVAL_FILE_OPERATIONS_H

#include <jansson.h>
#include <stdbool.h>
#include <stddef.h>

enum { REVIVAL_FILES_MAX_OFFSET = 65536, REVIVAL_FILES_MAX_PATH = 1024 };

/* Pin a directory below a verified mount without crossing a mount boundary. */
int revival_files_open_directory(int root_fd, const char *relative);

/* The caller verifies and pins the share directory, applies the share policy,
 * and limits the effective identity and mount namespace. All paths are
 * relative to that directory. The empty path denotes the share root.
 * The caller rejects embedded NULs when decoding JSON.
 */
json_t *revival_files_list(int root_fd, const char *share, const char *relative,
                          size_t offset, bool writable);

/* rename requires new_name, move requires destination, mkdir and delete take neither.
 * Unused arguments must be NULL. Returns 0 on success or -1 with errno set.
 */
int revival_files_mutate(int root_fd, const char *action, const char *relative,
                         const char *name, const char *destination,
                         const char *new_name, bool writable);

const char *revival_files_error(int error);

#endif
