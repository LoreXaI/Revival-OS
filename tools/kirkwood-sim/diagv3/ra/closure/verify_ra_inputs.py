"""Verify caller-supplied trusted images before starting the isolated guest."""
from pathlib import Path
from hashlib import sha256
import sys

PINS = {
 'launcher':'c839f6f906a4e3f338f12376a06f96f08de34578df9ca02f828034e772ddb5b3',
 'rootfs.ext4':'53d0f3c3965a621775a082bafcff5872c04f40272eb51cee35f3010e702d2f66',
 'versatile-pb.dtb':'c206bc0262f5573d19b640473b989c6b72a35b3171c70ff33add562e951cd216',
 'qemu-system-arm':'1b1bc4619af201162eae68483251c2f7c3b875218cdb270b296a9982f8decd49',
 'arm-linux-gcc':'ae384bb386a61a51921951ea0b3157d17dfefd1d77f73572c775710af15c5a00',
 'zImage':'b79282fc5c88b59222dbad7ea0eb7b2e0cffd8f333bfb148c8eaeb7ce38b9649',
}
if __name__=='__main__':
    root,images,qemu,kernel,cc=map(Path,sys.argv[1:])
    items=[root/'kernel/hr-softirq-01/guest.py',images/'rootfs.ext4',images/'versatile-pb.dtb',qemu,cc,kernel]
    for path,(name,pin) in zip(items,PINS.items()):
        if sha256(path.read_bytes()).hexdigest()!=pin:
            raise ValueError(name)
    if sha256((root/'buildroot/full-system/test-raid-startup-qemu.py').read_bytes()).hexdigest()!='dfa01ceae7b6d029a4fcf40c203aa4a9cac9684d7658730c9fab2b138bc04a38':
        raise ValueError('startup fixture')
