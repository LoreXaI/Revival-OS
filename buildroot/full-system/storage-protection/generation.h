/* SPDX-License-Identifier: GPL-3.0-or-later
 * Private to storage-protection.c. The bounded mailbox lives on /run. The
 * handoff lock protects only RAM admission, commit and the empty -> unlock
 * transition. Never wait for the evaluator while holding it. */
#define PENDING RUN "/pending"
#define OVERFLOW RUN "/overflow"
#define LIMIT 32
#define INPUT_SIZE 2048
#define BUSY 75

static int try_lock(int fd)
{
    if (!flock(fd, LOCK_EX|LOCK_NB))
        return 0;
    return errno == EWOULDBLOCK ? BUSY : 1;
}

static int open_lock(const char *relative)
{
    char path[PATH_MAX];
    if (!located(path,sizeof(path),relative))
        return -1;
    return open(path,O_WRONLY|O_CREAT|O_CLOEXEC|O_NOFOLLOW,0600);
}

static json_t *record_read(const char *relative, size_t limit, bool list)
{
    FILE *f=open_input(relative);
    if (!f)
        return errno==ENOENT ? (list ? json_array() : json_object()) : NULL;
    struct stat st;
    json_t *record=NULL;
    if (!fstat(fileno(f),&st) && S_ISREG(st.st_mode) && st.st_size>0 &&
        (unsigned long long)st.st_size<=limit)
        record=json_loadf(f,JSON_REJECT_DUPLICATES,NULL);
    fclose(f);
    if (list ? !json_is_array(record) : !json_is_object(record)) {
        json_decref(record);
        return NULL;
    }
    return record;
}

/* Compare validated settings, not padding or a mutable pointer. */
static void policy_key(const struct settings *policy, char key[384])
{
    size_t n=(size_t)snprintf(key,384,"%d:%d",policy->shutdown,policy->critical);
    for (size_t i=0;i<MAX_DISKS;i++)
        n+=(size_t)snprintf(key+n,384-n," %.64s:%d",policy->overrides[i].id,
                            policy->overrides[i].critical);
}

static json_t *queue_read(void)
{
    json_t *rows=record_read(PENDING,128*1024,true);
    size_t i;
    json_t *r;
    long long last=0;
    json_array_foreach(rows,i,r) {
        long long id=json_integer_value(json_object_get(r,"id"));
        json_t *input=json_object_get(r,"input");
        json_t *policy=json_object_get(r,"policy");
        long long interval=json_integer_value(json_object_get(r,"interval"));
        long long warning=json_integer_value(json_object_get(r,"warning"));
        if (!json_is_boolean(json_object_get(r,"submit")) ||
            !json_is_string(policy) || json_string_length(policy)>=384 ||
            interval<0 || interval>3600 || interval%60 ||
            (warning && (warning<50 || warning>CAPACITY_CRITICAL)) ||
            i>=LIMIT || id<=last || !json_is_string(input) ||
            json_string_length(input)>=INPUT_SIZE ||
            !json_is_integer(json_object_get(r,"interval")) ||
            !json_is_integer(json_object_get(r,"warning"))) {
            json_decref(rows);
            return NULL;
        }
        last=id;
    }
    return rows;
}

static long long request_id(json_t *record)
{
    return json_integer_value(json_object_get(record,"id"));
}

/* Never publish a new protection input until its complete request has
 * been admitted. A drain can finish the rename after the writer exits. */
static bool sync_input(json_t *rows)
{
    size_t n=json_array_size(rows);
    while (n) {
        json_t *row=json_array_get(rows,--n);
        if (json_is_true(json_object_get(row,"submit")))
            return publish(CACHE,json_string_value(json_object_get(row,"input")),0600);
    }
    return true;
}

static bool enqueue(json_t *rows, bool submit, const char *key)
{
    char input[INPUT_SIZE]={0};
    FILE *f=submit ? stdin : open_input(CACHE);
    if (!f && (submit || errno!=ENOENT))
        return false;
    if (f) {
        size_t n=fread(input,1,sizeof(input),f);
        bool valid=n && n<sizeof(input) && input[n-1]=='\n' && !memchr(input,0,n) && !ferror(f);
        fclose(f);
        char *end=memchr(input,'\n',n);
        if (!valid || !end)
            return false;
        *end=0;
        if (numeric(input)<0)
            return false;
        *end='\n';
    }
    struct timespec time;
    if (clock_gettime(CLOCK_BOOTTIME,&time))
        return false;
    long long id=(long long)time.tv_sec*1000000000+time.tv_nsec;
    size_t count=json_array_size(rows);
    if (!count) {
        json_auto_t *previous=record_read(RUN "/history",32768,false);
        if (!previous)
            return false;
        long long ack=json_integer_value(json_object_get(previous,"evaluated_id"));
        if (ack<0 || ack==LLONG_MAX)
            return false;
        if (id<=ack)
            id=ack+1;
    } else {
        long long tail=request_id(json_array_get(rows,count-1));
        if (tail==LLONG_MAX)
            return false;
        if (id<=tail)
            id=tail+1;
    }
    json_auto_t *row=json_pack("{s:s,s:b,s:I,s:s,s:I,s:i}","policy",key,
                               "submit",submit,"id",(json_int_t)id,"input",input,
                               "interval",(json_int_t)capacity_interval,"warning",capacity_warning);
    return id>0 && row && !json_array_append(rows,row) && json_publish(PENDING,rows,0600);
}

/* Retain a diagnostic receipt for superseded observations. Never replay a
 * superseded shutdown gate against newer data. History is committed last. */
static bool receipt(json_t *history, json_t *previous, long long id, long long stamp,
                    const char *mode, const struct alert *alert, bool current,
                    int capacity_rc, bool policy_match)
{
    json_t *old=json_object_get(previous,"receipts");
    json_auto_t *list=old ? json_copy(old) : json_array();
    json_auto_t *r=json_pack("{s:I,s:I,s:I,s:s,s:s,s:b}",
        "id",(json_int_t)id,"input_uptime",(json_int_t)stamp,"evaluated",(json_int_t)now,
        "mode",mode,"reason",alert->code ? alert->code : "-","current",current);
    json_auto_t *expired=input_expired ?
        json_pack("{s:I,s:s}","id",(json_int_t)id,"input",input_frame) :
        json_incref(json_object_get(previous,"last_expired"));
    if ((input_expired && !expired) || (expired && json_object_set(history,"last_expired",expired)))
        return false;
    if (!list || !r ||
        json_object_set_new(r,"expired",json_boolean(input_expired)) ||
        json_object_set_new(r,"disks",json_integer(disks_count)) ||
        json_object_set_new(r,"capacity_rc",json_integer(capacity_rc)) ||
        json_object_set_new(r,"policy_match",json_boolean(policy_match)) || (json_array_size(list)>=LIMIT && json_array_remove(list,0)) ||
        json_array_append(list,r) || json_object_set(history,"receipts",list) ||
        json_object_set_new(history,"evaluated_id",json_integer(id)))
        return false;
    json_t *critical=alert->priority>=60 ? r : json_object_get(previous,"last_critical");
    json_t *confirmed=same(mode,"shutdown") ? r : json_object_get(previous,"last_confirmed");
    return (!critical || !json_object_set(history,"last_critical",critical)) &&
        (!confirmed || !json_object_set(history,"last_confirmed",confirmed));
}
