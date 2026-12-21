#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Read committed source, compile the policy with the project's synthetic NSS.
set -euo pipefail
ulimit -c 0
umask 077
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
include=()
libs=(-ljansson)
if [[ -n ${JANSSON_PREFIX:-} ]]; then
    include=(-I"$JANSSON_PREFIX/include")
    libs=("$JANSSON_PREFIX/lib/libjansson.a")
fi
for ref in 15850a19714bd41dd13674e608ebdb58d1ec97c7 8caabe228351774008f58f93c66f67821f08e9f4; do
    for name in test-share-policy.c share-policy.c share-policy.h; do
        git show "$ref:buildroot/full-system/access/$name" >"$work/$name"
    done
    git show "$ref:ui/phase4/accounts.js" >"$work/accounts.js"
    cat >"$work/check.c" <<'C'
#define main original_main
#include "test-share-policy.c"
#undef main
#include <stdio.h>
int main(void) {
    struct share_policy policy;
    json_t *value=record("[]");
    assert(json_object_set_new(value,"version",json_integer(2))==0);
    json_t *groups=json_pack("[{s:s,s:i,s:s},{s:s,s:i,s:s}]",
        "name","readers","gid",3101,"permission","read",
        "name","editors","gid",3102,"permission","write");
    assert(groups && json_object_set_new(value,"primary_groups",groups)==0);
    assert(share_policy_parse(value,"data",&policy) && policy.primary_by_group);
    json_decref(value);
    const char *names[]={"alice","bob","carol","dave"};
    for (int i=0;i<4;i++) {
        const enum share_permission grant=share_policy_permission(&policy.primary,names[i]);
        printf("%s %s\n",names[i],grant==SHARE_WRITE?"rw":grant==SHARE_READ?"ro":"none");
    }
}
C
    cc -std=c11 -O2 -Wall -Wextra -Werror "${include[@]}" "$work/check.c" "$work/share-policy.c" \
      -Wl,--wrap=getgrnam_r "${libs[@]}" -o "$work/check"
    "$work/check" > "$work/permissions"
    echo "$ref"
    node - "$work/accounts.js" "$work/permissions" <<'JS'
const fs = require('node:fs'), assert = require('node:assert/strict');
const code = fs.readFileSync(process.argv[2], "utf8");
const policy = code.match(/const grant = samba\.users\.find\([^;]+;\s*const policy = [^;]+;/g);
assert.equal(policy.length, 1);
const render = new Function("samba", "user", policy[0] + " return policy;");
const rows = fs.readFileSync(process.argv[3],"utf8").trim().split("\n");
assert.deepEqual(rows, ["alice ro","bob rw","carol rw","dave none"]);
for (const row of rows) {
    const [name, configured] = row.split(" ");
    const user = {name, linked:true, syncing:false, permission:"groups"};
    const label = render({writable:true,primary_by_group:true,users:[user]},user);
    console.log(name,configured,label);
    assert.equal(label,"Sola lettura"); // Characterize these revisions only.
}
JS
done
