/* Exercise the stored SFTP policy parser without starting a service. */
#define main sftp_entry
#include "sftp-data.c"
#undef main
#include <assert.h>

int main(void)
{
    struct policy policy;
    json_auto_t *record=json_loads(
        "{\"enabled\":false,\"accounts\":[3000],\"shares\":["
        "{\"name\":\"Test\",\"directory\":\"Test\",\"groups\":[]}]}",0,NULL);
    assert(record);
    json_t *groups=json_object_get(json_array_get(json_object_get(record,"shares"),0),"groups");
    json_t *users=json_object_get(record,"accounts");
    assert(!json_array_append_new(groups,json_pack("{s:i,s:s}","gid",3101,"permission","read")));
    for (int id=2999;id<=3256;id++) {
        assert(!json_array_set_new(users,0,json_integer(id)));
        assert(parse_policy(record,false,&policy)==(id>=3000 && id<=3255));
    }
    assert(!json_array_set_new(users,0,json_integer(3032)));
    assert(!json_array_clear(groups));
    for (int id=3099;id<=3356;id++) {
        assert(!json_array_append_new(groups,json_pack("{s:i,s:s}","gid",id,"permission","read")));
        assert(parse_policy(record,false,&policy)==(id>=3100 && id<=3355));
        assert(!json_array_clear(groups));
    }
    for (int id=3116;id<=3132;id++) {
        assert(!json_array_append_new(groups,json_pack("{s:i,s:s}","gid",id,"permission","read")));
        assert(parse_policy(record,false,&policy)==(id<3132));
    }
    assert(!json_array_remove(groups,16));
    assert(!json_array_set(groups,15,json_array_get(groups,0)));
    assert(!parse_policy(record,false,&policy));
    puts("PASS SFTP native GID range, grant count and duplicate rejection");
}
