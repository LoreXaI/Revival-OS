"""Generate disposable test implementation using exact local source excerpts."""
from pathlib import Path
import sys

src=Path(__file__).with_name('xor_p_native.c').read_text()
kernel=Path(sys.argv[1])

def excerpt(text,begin,end):
    a=text.index(begin)
    return text[a:text.index(end,a)]

arm=(kernel/'arch/arm/include/asm/xor.h').read_text()
generic=(kernel/'include/asm-generic/xor.h').read_text()
print((kernel/'include/linux/raid/xor.h').read_text())
print('#ifdef __arm__')
print(excerpt(arm,'#define __XOR','static void\nxor_arm4regs_2'))
print(excerpt(arm,'static void\nxor_arm4regs_3','static void\nxor_arm4regs_4'))
print('static struct xor_block_template native = { .do_3 = xor_arm4regs_3, .name = "arm4regs" };')
print('#else')
print(excerpt(generic,'static void\nxor_8regs_3','static void\nxor_8regs_4'))
print('static struct xor_block_template native = { .do_3 = xor_8regs_3, .name = "8regs" };')
print('#endif')
print('static struct xor_block_template *active_template=&native;')
print(excerpt((kernel/'crypto/xor.c').read_text(),'void\nxor_blocks(', 'EXPORT_SYMBOL(xor_blocks)'))
print(excerpt(src,'#define GUARD','static DEFINE_MUTEX'))
print(excerpt(src,'struct xl_transfer {','static bool exact('))
print(excerpt(src,'static u32 step','static u64 writer_time'))
print(excerpt(src,'/* Stamp D0','static int measure'))
