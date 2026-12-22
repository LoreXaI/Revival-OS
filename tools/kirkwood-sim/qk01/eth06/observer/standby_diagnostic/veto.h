/* SPDX-License-Identifier: GPL-3.0-or-later */
#ifndef STORAGE_VETO_H
#define STORAGE_VETO_H
#include <stdint.h>
/* The reader is single threaded. A second veto may mask a first one when
 * rechecking the publication after sample_body(). Keep both reasons. */
int storage_reject(const char *id, unsigned slot);
void storage_publication(uint64_t stamp);
#define BAD(id, expr) ((expr) && storage_reject(#id,0))
#define BAD_AT(id, slot, expr) ((expr) && storage_reject(#id,(slot)+1))
#endif
