if(!strcmp(argv[1],"equal") || !strcmp(argv[1],"short")){
    unsigned short_tail=!strcmp(argv[1],"short");
    unsigned cut=(10016+160-short_tail)*4096;
    OK(!truncate(PATH,cut));
    OK(cmd(3,fd)==8);
    scan(fd,0,10016*4096);
    state(3); OK(status[3]==46 && status[4]==4128);
    scan(fd,10016*4096,sizeof(buf));
    state(3); OK(status[3]==47-short_tail);
    unsigned limit=cut/sizeof(buf)*sizeof(buf);
    scan(fd,10032*4096,limit-10032*4096);
    if(limit!=cut){
        fill(limit);
        OK(pread(fd,buf,sizeof(buf),limit)==cut-limit && !memcmp(buf,ref,cut-limit));
    }
    OK(pread(fd,buf,1,cut)==0);
    state(3); OK(status[3]==47-short_tail);
    printf("BOUNDARY marker=10016 remaining=%u grants=%u\n",160-short_tail,status[3]);
    OK(cmd(0,0)==8); state(0);
}
