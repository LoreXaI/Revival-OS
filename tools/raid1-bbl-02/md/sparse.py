"""Private synthetic geometry only. Copy allocated extents, never scan a sparse hole."""
from pathlib import Path
import errno, os, struct, sys

SECTOR=512
START=2048
SHORT=131072
USED=3903891112
FULL=USED+256+16
LIMIT=72<<20


def require(ok,why):
    if not ok: raise ValueError(why)


def extents(stream):
    fd=stream.fileno()
    length=os.fstat(fd).st_size
    off=total=0
    while off<length:
        try: pos=os.lseek(fd,off,os.SEEK_DATA)
        except OSError as e:
            if e.errno==errno.ENXIO: break
            raise
        off=os.lseek(fd,pos,os.SEEK_HOLE)
        total+=off-pos
        require(pos<off<=length and total<=LIMIT,'sparse bounds')
        buf=os.pread(fd,off-pos,pos)
        require(len(buf)==off-pos,"short extent")
        yield pos,buf


def clone(source,destination):
    require(source.is_file() and not source.is_symlink() and source.name in ('member0','member1'),'member')
    with source.open('rb',buffering=0) as s, destination.open('xb',buffering=0) as t:
        t.truncate(source.stat().st_size)
        for pos,buf in extents(s):
            for i in range(0,len(buf),65536):
                chunk=buf[i:i+65536]
                if chunk.count(0)!=len(chunk):
                    require(os.pwrite(t.fileno(),chunk,pos+i)==len(chunk),'copy')


def csum(sb):
    require(struct.unpack_from('<I',sb,220)[0]==128,'max_dev')
    words=list(struct.unpack_from('<128I',sb))
    words[54]=0
    value=sum(words)
    return ((value&0xffffffff)+(value>>32))&0xffffffff


def synthesize(directory,output,wide):
    length=FULL if wide else SHORT
    offset=(length-16)&~7
    used=offset-256
    output.mkdir()
    for role in (0,1):
        src=directory/f'member{role}'
        target=output/src.name
        require(src.is_file() and src.stat().st_size==68<<20 and not src.is_symlink(),'small synthetic disk')
        with src.open('rb',buffering=0) as s,target.open('xb',buffering=0) as t:
            mbr=bytearray(s.read(512))
            require(struct.unpack_from('<II',mbr,486)==(START,SHORT),'MBR')
            struct.pack_into('<I',mbr,490,length)
            sb=bytearray(os.pread(s.fileno(),4096,(START+SHORT-16)*SECTOR))
            require(struct.unpack_from('<I',sb,216)[0]==csum(sb),'input checksum')
            require(struct.unpack_from('<III',sb)==(0xa92b4efc,1,0),'clean input')
            require(struct.unpack_from('<Q',sb,80)[0]==130800 and not any(sb[185:192]),'legacy')
            struct.pack_into('<Q',sb,80,used)
            struct.pack_into('<QQ',sb,136,used,offset)
            struct.pack_into('<I',sb,216,csum(sb))
            t.truncate((START+length+6144)*SECTOR)
            for pos,buf in extents(s):
                end=min(pos+len(buf),(START+130800)*SECTOR)
                if end>pos: require(os.pwrite(t.fileno(),buf[:end-pos],pos)==end-pos,'data')
            require(os.pwrite(t.fileno(),mbr,0)==len(mbr),'MBR')
            require(os.pwrite(t.fileno(),sb,(START+offset)*SECTOR)==len(sb),'SB')
            require(target.stat().st_blocks*512<LIMIT,'allocated')


if __name__=='__main__':
    os.umask(0o077)
    require(sys.argv[3] in ('short','wide'),'profile')
    synthesize(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3]=='wide')
