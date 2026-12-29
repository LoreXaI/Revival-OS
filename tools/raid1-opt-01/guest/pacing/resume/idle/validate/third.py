from pathlib import Path
import sys
p=Path(sys.argv[1])/"drivers/md/md.c"
s=p.read_text()
for a,b in [('if (p == prod08)','if (k == 3) log08(70, !strcmp(p->comm,"timeline") ? 1 : !strcmp(p->comm,"third") ? 2 : 3);\n\tif (p == prod08)'),('if ((bits & 6) || !(bits & 1))','if (pass08 != 18 && ((bits & 6) || !(bits & 1)))'),('if (pass08 == 4 && mddev->gendisk)','if ((pass08 == 4 || pass08 == 18) && mddev->gendisk)')]:
    assert s.count(a)==1
    s=s.replace(a,b)
p.write_text(s)
