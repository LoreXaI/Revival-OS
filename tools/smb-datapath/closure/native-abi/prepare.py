#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Reuse the frozen Samba scope, shape filter and isolated launcher."""
from pathlib import Path
import sys

lab, dst = map(Path, sys.argv[1:])


def replace(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"unexpected layout: {old}")
    return text.replace(old, new)


# build.sh first verifies every historical source against SHA256SUMS.
text = (lab/"tx.c").read_text()
text = text[:text.index("/* Measurement control")]
text = replace(text, '#include "stream.h"', '#include <string.h>\n#include "lab.h"')
text = replace(text, "static int gather_mode;\n", "")
text = text[:text.index('    if (!strcmp(mode, "stream96"')] + """
    if (!strcmp(mode, "native32")) limit = 32 * 1024;
    else if (!strcmp(mode, "native120")) limit = 120 * 1024;
    else _exit(72);
    const char *profile = secure_getenv("REVIVAL_CCM_LAB");
#ifdef OFFLINE_CHECKS
    if (!profile || strcmp(profile, "software")) _exit(72);
#else
    if (!profile || strcmp(profile, "afalg")) _exit(72);
#endif
""" + text[text.index("    if (!path)"):]
(dst/"scope.inc").write_text(text)

launcher = (lab/"serve-tx.c").read_text()
launcher = launcher[:launcher.index("        char preload")] + """
        char preload[160], trace_path[160];
        snprintf(preload,sizeof(preload),"%s/../tx-native.so",argv[1]);
        unsetenv("REVIVAL_SMB_AEAD_TIMINGS");
        unsetenv("REVIVAL_SMB_TX_LOG");
        unsetenv("REVIVAL_SMB_P1");
#ifndef CLEAN_MEASURE
        snprintf(trace_path,sizeof(trace_path),"%s/state/native.csv",argv[1]);
        int trace=open(trace_path,O_WRONLY|O_CREAT|O_EXCL|O_CLOEXEC|O_NOFOLLOW,0600);
        if(trace<0 || close(trace) || setenv("REVIVAL_SMB_TX_LOG",trace_path,1))_exit(3);
#else
        (void)trace_path;
#endif
""" + launcher[launcher.index('        if(setenv("LD_PRELOAD"'):]
(dst/"launcher.c").write_text(launcher)
