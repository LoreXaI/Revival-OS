#ifndef REVIVAL_MEDIA_MOVE_H
#define REVIVAL_MEDIA_MOVE_H
#include <stdbool.h>
#include <sys/types.h>

/* All directory descriptors refer to pinned directories on one verified
 * volume. The stage lives below the root-owned amule branch, outside the
 * application's writable directory. Serialize recovery and publication
 * using the stage's exclusive flock. */
int media_stage_open(int branch, int incoming, bool create);
int media_stage_recover(int stage, int incoming, uid_t share_uid);
bool media_file_ready(int incoming, const char *name);
int media_file_move(int stage, int incoming, int destination, int volume, int branch,
                    const char *incoming_name, const char *dest_path, const char *name,
                    uid_t share_uid, bool *committed);
#endif
