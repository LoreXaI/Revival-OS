from pathlib import Path
import sys
import shutil
import difflib

src = Path(sys.argv[1])
orig = (src / 'format.h').read_text()
a=orig.index('    for (size_t offset = 0;',orig.index('static void counters('))
b=orig.index('        put_u32(',a)
prefix='''    if (!padded)
        return;
    stream = __builtin_assume_aligned(stream, 4);
    stream[0] = 3;
    memcpy(stream + 1, nonce, NONCE);
'''
ctr=prefix+'''    put_u32(stream + 1 + NONCE, first);
    for (size_t offset = BLOCK; offset < padded; offset += BLOCK) {
        memcpy(stream + offset, stream, 1 + NONCE);
'''
reg=prefix+'''    put_u32(stream + 1 + NONCE, first);
    uint32_t x, y, z;
    memcpy(&x, stream, 4);
    memcpy(&y, stream + 4, 4);
    memcpy(&z, stream + 8, 4);
    for (size_t offset = BLOCK; offset < padded; offset += BLOCK) {
        memcpy(stream + offset, &x, 4);
        memcpy(stream + offset + 4, &y, 4);
        memcpy(stream + offset + 8, &z, 4);
'''
arm=prefix+'''    extern void fill(uint8_t *, uint32_t, uint32_t);
    fill(stream, first, padded / BLOCK);
}
'''
variants={'REF':orig,'CTR':orig[:a]+ctr+orig[b:],'REG':orig[:a]+reg+orig[b:]}
variants.update({f'U{u}':orig[:a]+arm for u in (1,4,8)})
for name, text in variants.items():
    root=Path(name)
    root.mkdir(exist_ok=True)
    for f in ('tx.h','tx.c','bridge.c','abi.h','exports.map'):
        shutil.copyfile(src/f,root/f)
    (root/'format.h').write_text(text)
    if name in ('CTR','REG'):
        rel='buildroot/full-system/samba-s1/format.h'
        (root/'format.patch').write_text(''.join(difflib.unified_diff(orig.splitlines(True),text.splitlines(True),'a/'+rel,'b/'+rel)))
