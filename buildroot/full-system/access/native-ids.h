#ifndef REVIVAL_NATIVE_IDS_H
#define REVIVAL_NATIVE_IDS_H

/* The account limit concerns live identities, including locked ones.
 * UID and GID are independent namespaces. Never recycle retired IDs. */
#define MAX_NATIVE_USERS 32
#define MIN_NATIVE_UID 3000
#define MAX_NATIVE_UID 3255

#endif
