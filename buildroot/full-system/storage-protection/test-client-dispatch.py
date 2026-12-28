#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the actual decision and compensation fragments with deterministic RPC doubles."""
from pathlib import Path
import os, subprocess as sp, tempfile, shlex

root = Path(__file__).resolve().parents[3]
rt = (root/'apps/rtorrent/web/revival-torrents.cpp').read_text()
am = (root/'buildroot/package/revival-lan-observer/amule-gateway.c').read_text()
def snippet(src,start,stop):
    i=src.index(start)
    return src[i:src.index(stop,i)]

assert 'if (requiresPermit(action) && !revival_permit(&acquisition))' in rt
assert rt.index('beforeDispatch(method);') < rt.index('ssize_t sent = send(')
assert 'acquisition_required = starts_download(method, route, body, length);' in am
assert am.index('acquisition_required && !revival_revalidate') < am.index('curl_easy_perform(curl)')
source = """
#include <cassert>
#include <unistd.h>
#include <string>
#include <string_view>
#include <vector>
#include <cstring>
struct StorageChanged {};
struct Lost {};
bool acquisition;
bool revival_revalidate(const bool *token) { return *token; }
""" + snippet(rt,"bool requiresPermit(","struct Invalid") + """
using std::string;
struct Arg { int get(){return 0;} };
struct Rpc {
    bool fail = false;
    int sent=0, erased=0, released=0, restored=0;
    void call(const char *method, int) {
        beforeDispatch(method);
        if (!strcmp(method,"d.start")) { ++sent; if (fail) throw Lost{}; }
        else { assert(!strcmp(method,"d.erase")); ++erased; }
    }
};
Arg target(Rpc&,const string&) {return {};}
void releaseSessionHold(Rpc& rpc,const string&, const string& prior){
    ++rpc.released;
    if (prior=="verify") acquisition=false;
}
void setCustom(Rpc&,const string&,const string&,const string& value){assert(value=="verify");}
void durableSession(Rpc& rpc,const string&,const string& value){assert(value=="verify"); ++rpc.restored;}
void start(Rpc& rpc) {
    string hash="new";
    std::vector<string> held{"old"};
    struct { bool explicitMode=true,verifyOnly=false; } options;
""" + snippet(rt, "    std::string createdPath;", "    try {\n        setString") + snippet(rt,
    "    if (options.explicitMode && !options.verifyOnly) {\n        try", "    return options.explicitMode") + """
}
void resume(Rpc& rpc){
    string hash="new";
    bool verification=true;
""" + snippet(rt, "    if (verification) {\n        if (!revival_revalidate", "std::vector<std::string> heldPredecessors") + """
int main(){
    for (auto action: {"add","add-file","prepare-magnet","apply-magnet","resume","recheck"})
        assert(requiresPermit(action));
    for (auto action: {"list","stop","remove","pause"}) assert(!requiresPermit(action));
    for (auto cmd: {"load.verbose","load.start_verbose","d.start","d.check_hash","revival.verify_only.recheck"}) {
        acquisition=true; beforeDispatch(cmd);
        acquisition=false;
        try { beforeDispatch(cmd); assert(false); } catch (const StorageChanged&) {}
    }
    for (auto cmd: {"d.stop","d.erase","d.close"}) beforeDispatch(cmd);
    Rpc a;
    try { start(a); assert(false); } catch (const StorageChanged&) {}
    assert(a.erased==1 && a.released==1 && a.sent==0);
    Rpc b;
    acquisition=true; b.fail=true;
    try { start(b); assert(false); } catch (const Lost&) {}
    assert(!b.erased && !b.released && b.sent==1);
    Rpc c;
    start(c);
    assert(c.sent==1 && !c.erased && !c.released);
    Rpc d;
    try { resume(d); assert(false); } catch (const StorageChanged&) {}
    assert(d.restored==1 && d.released==1 && d.sent==0);
}
"""
csrc = """
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <jansson.h>
struct bytes { char *data; size_t length; };
static int reads;
static long reply_status;
static const char *shared_response;
static int64_t monotonic_ms(void) { return 100; }
static long request(const char *route, const char *method, const char *input, size_t length,
                    const char *token, bool login, struct bytes *result, int64_t deadline) {
    assert(!strcmp(route, "api/v1/shared/22222222222222222222222222222222"));
    assert(!strcmp(method,"GET") && !input && !length && !strcmp(token,"fixture") && !login);
    assert(deadline == 1600);
    ++reads;
    result->length = strlen(shared_response);
    result->data = malloc(result->length + 1);
    memcpy(result->data, shared_response, result->length + 1);
    return reply_status;
}
""" + snippet(am,'static bool starts_download(', 'static bool safe_body(') + snippet(
    am, 'static bool link_identity(', 'int main(void)') + r'''
#define HASH "22222222222222222222222222222222"
#define LINK "ed2k://|file|Demo%20AICH|9023306514|" HASH "|h=AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA|/"

static void check_shared(const char *link, const char *original, const char *found) {
    char input[512], output[512];
    snprintf(input, sizeof(input), "{\"links\":[\"%s\"]}",link);
    snprintf(output, sizeof(output), "{\"results\":[{\"id\":\"%s\",\"ok\":false,"
             "\"error\":{\"code\":\"%s\"}}]}",link,original);
    struct bytes bytes = {.length=strlen(output)};
    bytes.data = malloc(bytes.length+1);
    memcpy(bytes.data, output, bytes.length+1);
    describe_shared_link(input, strlen(input), &bytes, "fixture", 10000);
    assert(strstr(bytes.data, found));
    free(bytes.data);
}
int main(void) {
    assert(starts_download("POST","downloads",NULL,0));
    assert(starts_download("POST","search/results/abcd/download",NULL,0));
    assert(!starts_download("DELETE","downloads/abcd",NULL,0));
    assert(!starts_download("GET","downloads",NULL,0));
    const char *bodies[] = {"{\"action\":\"resume\"}", "{\"action\":\"stop\"}",
                            "{\"action\":\"pause\"}", "{\"priority\":2}"};
    for (int i=0;i<4;i++) {
        const char *b=bodies[i];
        assert(starts_download("PATCH","downloads",b,strlen(b))==(i==0));
        assert(starts_download("PATCH","downloads/abcd",b,strlen(b))==(i==0));
    }
    reply_status = 200;
    shared_response = "{\"hash\":\"" HASH "\",\"size_bytes\":9023306514,\"incomplete\":false}";
    check_shared(LINK, "amuled_rejected", "already_shared");
    check_shared(LINK, "ec_unavailable", "ec_unavailable");
    check_shared("ed2k://|file|bad|9023306514|" HASH "|h=bad|/", "amuled_rejected", "amuled_rejected");
    assert(reads == 1);
    shared_response = "{\"hash\":\"" HASH "\",\"size_bytes\":100,\"incomplete\":false}";
    check_shared(LINK, "amuled_rejected", "amuled_rejected");
    shared_response = "{\"hash\":\"" HASH "\",\"size_bytes\":9023306514,\"incomplete\":true}";
    check_shared(LINK, "amuled_rejected", "amuled_rejected");
    reply_status = 404;
    check_shared(LINK, "amuled_rejected", "amuled_rejected");
    assert(reads == 4);
}
'''
with tempfile.TemporaryDirectory() as work:
    for lang,cc,code in [('c++',os.getenv('CXX','c++'),source),('c',os.getenv('CC','cc'),csrc)]:
        cmd=[cc,'-Wall','-Wextra','-Werror','-o',work+'/test','-x',lang,'-','-x','none']
        if lang=='c':
            prefix=Path(os.environ['JSON_PREFIX'])
            cmd += ['-I'+str(prefix/'include'), prefix/'lib/libjansson.a']
        sp.run(cmd,input=code,text=True,check=True)
        sp.run(shlex.split(os.getenv('RUNNER',''))+[work+'/test'],check=True,timeout=10)
print('PASS acquisition routing, veto before start, lost reply, restoration and shared-link diagnosis')
