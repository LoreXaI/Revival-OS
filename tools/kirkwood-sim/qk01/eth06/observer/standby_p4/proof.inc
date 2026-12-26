/* SPDX-License-Identifier: GPL-3.0-or-later */
/* P4 is a lab-only, single-channel reader. Two descriptors stay open
 * across sample_body. Neither a replacement nor a failed read is retried. */
struct publication {
    struct stat st;
    char line[256];
};

static bool read_publication(int fd, struct publication *p)
{
    struct stat *s=&p->st;
    if(fstat(fd,s) || !S_ISREG(s->st_mode) || s->st_uid!=OWNER ||
       s->st_gid!=GROUP || s->st_nlink!=1 || (s->st_mode&07777)!=0644 ||
       s->st_size<=0 || (uint64_t)s->st_size>=sizeof(p->line)) return false;
    size_t n=(size_t)s->st_size;
    if(pread(fd,p->line,sizeof(p->line),0)!=(ssize_t)n ||
       p->line[n-1]!='\n' || memchr(p->line,0,n)) return false;
    p->line[n]=0;
    return true;
}

static bool unchanged(int fd, const struct publication *old)
{
    struct publication p;
    return read_publication(fd,&p) && p.st.st_size==old->st.st_size &&
           !strcmp(p.line,old->line);
}

/* Exact v1 representation, including one LF. No signed or padded fields. */
static bool fields_v1(const char *s, uint64_t *v, size_t count)
{
    if(strncmp(s,"v1 ",3)) return false;
    s+=3;
    for(size_t i=0;i<count;i++){
        size_t n=strspn(s,"0123456789");
        if(!n || n>19 || (*s=='0' && n>1) ||
           s[n]!=(i+1==count?'\n':' ')) return false;
        uint64_t value=0;
        for(size_t j=0;j<n;j++) value=value*10+(unsigned)(s[j]-'0');
        if(value>INT64_MAX) return false;
        v[i]=value;
        s+=n+1;
    }
    return !*s;
}

struct proof_token {
    uint64_t v[13];
    dev_t device;
    ino_t proof_inode;
};

static bool bound(const struct publication *gate,const struct publication *proof,
                  struct proof_token *now,const struct proof_token *prev)
{
    uint64_t g[6], *v=now->v;
    if(BAD(PROOF_FIELDS, !fields_v1(proof->line,v,13)) ||
       BAD(PROOF_REV, !v[0]) ||
       BAD(PROOF_BIND, !v[1] || v[1]!=gate->st.st_ino ||
           proof->st.st_dev!=gate->st.st_dev) ||
       BAD(PROOF_DECISION, !fields_v1(gate->line,g,6) ||
           memcmp(g,v+2,sizeof(g)))) return false;
    now->device=proof->st.st_dev;
    now->proof_inode=proof->st.st_ino;
    for(int i=0;i<5;i++){
        uint64_t last=v[8+i], bit=v[3+i];
        if(BAD(PROOF_LAST, bit>1 || (bit ? last!=v[0] : last>=v[0])))
            return false;
    }
    if(!prev->v[0]) return true;
    /* No new or forgotten blocking revision for any class in this window. */
    return !BAD(PROOF_BACK, v[0]<prev->v[0] || v[2]<prev->v[2] ||
                prev->device!=now->device) &&
           !BAD(PROOF_REWRITE, v[0]==prev->v[0] &&
                (prev->proof_inode!=now->proof_inode ||
                 memcmp(v,prev->v,sizeof(now->v)))) &&
           !BAD(PROOF_BLOCK, memcmp(v+8,prev->v+8,5*sizeof(*v)));
}

static const char *observe(const struct guard *g,struct response *r,
                           struct proof_token *prev)
{
    memset(&diag,0,sizeof(diag));
    memcpy(diag.markers,"------",6);
    diag.generation=generation(g->fd);
    if(!settled(g->fd,0)) return "storage";
    struct stat dir,live;
    if(BAD(PROOF_DIR, fstatat(g->fd,"run/revival-storage-protection",&dir,AT_SYMLINK_NOFOLLOW) ||
           !S_ISDIR(dir.st_mode)))
        return "storage";
    int gate=regular(g->fd,PROTECT "gate",O_NOFOLLOW);
    if(BAD(GATE_OPEN, gate<0)) return "storage";
    int proof=regular(g->fd,PROTECT "gate-proof",O_NOFOLLOW);
    struct publication a,b;
    struct proof_token candidate={0};
    const char *error="storage";
    if(!BAD(PROOF_OPEN, proof<0) && !BAD(GATE_META, !read_publication(gate,&a)) &&
       !BAD(PROOF_META, !read_publication(proof,&b))){
        error=sample_body(g,r,(struct bytes){a.line,(size_t)a.st.st_size});
        barrier("gate");
        if(BAD(GATE_LOOKUP, fstatat(g->fd,PROTECT "gate",&live,AT_SYMLINK_NOFOLLOW)) ||
           BAD(GATE_DEVICE, a.st.st_dev!=live.st_dev) ||
           BAD(GATE_INODE, a.st.st_ino!=live.st_ino) ||
           BAD(PROOF_LOOKUP, fstatat(g->fd,PROTECT "gate-proof",&live,AT_SYMLINK_NOFOLLOW)) ||
           BAD(PROOF_INODE, b.st.st_dev!=live.st_dev || b.st.st_ino!=live.st_ino) ||
           BAD(GATE_CHANGED, !unchanged(gate,&a)) ||
           BAD(PROOF_CHANGED, !unchanged(proof,&b)) ||
           BAD(PROOF_INODE, fstatat(g->fd,PROTECT "gate-proof",&live,AT_SYMLINK_NOFOLLOW) ||
               b.st.st_dev!=live.st_dev || b.st.st_ino!=live.st_ino) ||
           BAD(GATE_INODE, fstatat(g->fd,PROTECT "gate",&live,AT_SYMLINK_NOFOLLOW) ||
               a.st.st_dev!=live.st_dev || a.st.st_ino!=live.st_ino) ||
           BAD(PROOF_DIR, fstatat(g->fd,"run/revival-storage-protection",&live,AT_SYMLINK_NOFOLLOW) ||
               dir.st_dev!=live.st_dev || dir.st_ino!=live.st_ino) ||
           !settled(g->fd,2) || (!error && !bound(&a,&b,&candidate,prev)))
            error="storage";
    }
    if(proof>=0 && BAD(PROOF_CLOSE, close(proof))) error="storage";
    if(BAD(GATE_CLOSE, close(gate))) error="storage";
    if(!error) *prev=candidate;
    return error;
}
