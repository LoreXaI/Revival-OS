"""Re-use HR-SOFTIRQ-01 launcher and RAID startup fixture on a temporary system."""
from pathlib import Path
import sys
import hashlib

root=Path(sys.argv.pop(1)).resolve()
launcher=root/'kernel/hr-softirq-01/guest.py'
s=launcher.read_text()
print('launcher',hashlib.sha256(s.encode()).hexdigest())
s=s.replace("here.parents[1]/'buildroot","root/'buildroot")
s=s.replace("('collect','fixture')","('fixture',)").replace("'256','-nographic'","'128','-nographic'")
s=s.replace("'-netdev','user,id=labnet,restrict=on','-device','rtl8139,netdev=labnet,romfile=',","'-nic','none',")
s=s.replace("root=/dev/sda1 rootwait","v3.synthetic=1 root=/dev/sda1 rootwait")
s=s.replace("files=work/'tools'", """(work/'root.ext4').unlink()
        (work/'state.ext4').unlink()
        files=work/'tools'""")
s=s[:s.index('        for key in')] + s[s.index("if __name__=="):]
exec(compile(s,str(launcher),'exec'))
