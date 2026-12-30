#!/usr/bin/env python3
"""Generate the private v3 delta against pin-checked kit2. No live controls."""
import difflib
from hashlib import sha256
from pathlib import Path
import sys

DRIVER='drivers/net/ethernet/marvell/mv643xx_eth.c'
PHY='kernel/phy01.c'
PINS={DRIVER:'47b1b71cddfcdb1d1ac26b2e1b1eacb1b2d3254d95c574195e06c85c1e53c22e',
      PHY:'68f56b31ecec76e21fe82691b55cd1f0e853d523c6fc7988f7689bdb64062c9a'}


def change(src,old,new):
    if src.count(old)!=1:
        raise ValueError(old)
    return src.replace(old,new)


def driver(src):
    return change(src,'\t\tcommand = rdlp(mp, TXQ_COMMAND) & 0xff;',r'''		/* No replacement readback. The control word is ordinary RAM.
		 * Modes 0/1/2/8 retain the kit2 command sample. Outside END
		 * a skipped sample must not look like a disabled queue.
		 */
		if ((int_cause & INT_TX_END) ||
		    !(READ_ONCE(hr_diag_control) & (4U << 16)))
			command = rdlp(mp, TXQ_COMMAND) & 0xff;
		else
			command = U32_MAX;''')


def phy(src):
    src=change(src,'static bool used;',r'''/* One owner for both transient experiments. */
bool v3_claim(void);
void v3_release(void);
bool v3_claim(void)
{
	return atomic_cmpxchg(&opened, 0, 1) == 0;
}

void v3_release(void)
{
	atomic_set(&opened, 0);
}

static bool used;''')
    src=change(src,'if (atomic_cmpxchg(&opened, 0, 1))','if (!v3_claim())')
    src=change(src,'atomic_set(&opened, 0);\n\treturn 0;', 'v3_release();\n\treturn 0;')
    src=change(src,'''(a[0] & ~PHY_MASK) || a[1] > 2 ||
		   (!a[0] && (a[1] != 2 || a[2] != 1)) ||''',
    '''(a[0] & ~PHY_MASK) ||
		   (a[1] > 2 && a[1] != 4 && a[1] != 8) ||
		   (a[1] >= 4 && (a[0] & PHY_DECIDE)) ||
		   (!a[0] && (a[1] < 2 || a[2] != 1)) ||''')
    src=change(src,'static int __init register01(void)',r'''/* Snapshot of ordinary RAM only. Do not read the MAC for admission. */
static ssize_t status_v3(struct file *file, char __user *dst,
			 size_t n, loff_t *pos)
{
	char text[56];
	unsigned long flags;
	u32 ctl;
	int len, owner;

	if (!capable(CAP_SYS_ADMIN))
		return -EPERM;
	raw_spin_lock_irqsave(&events_lock, flags);
	ctl = READ_ONCE(hr_diag_control);
	owner = atomic_read(&opened);
	raw_spin_unlock_irqrestore(&events_lock, flags);
	len = scnprintf(text, sizeof(text), "v3 tx=%u mask=%u owner=%d\n",
			ctl >> 16, ctl & 0xffff, owner);
	return simple_read_from_buffer(dst, n, pos, text, len);
}

static const struct proc_ops status_ops = { .proc_read = status_v3 };

static int __init register01(void)''')
    return change(src,'\treturn proc_create("revival_hr"', '''	if (!proc_create("revival_v3", 0400, NULL, &status_ops))
		return -ENOMEM;
	return proc_create("revival_hr"''')


def generate(root):
    for name,fn in [(DRIVER,driver),(PHY,phy)]:
        path=root/name
        if sha256(path.read_bytes()).hexdigest()!=PINS[name]:
            raise ValueError(name)
        data=path.read_text()
        yield from difflib.unified_diff(data.splitlines(True),fn(data).splitlines(True),
                                        'a/'+name,'b/'+name)


if __name__=='__main__':
    sys.stdout.writelines(generate(Path(sys.argv[1])))
