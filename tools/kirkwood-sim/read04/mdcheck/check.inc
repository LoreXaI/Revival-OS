/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Simulate a failed completion for each selected member. */
static int fail(struct r1conf *conf, struct r1bio *r1_bio, struct md_rdev *rdev, struct bio *bio)
{
	int uptodate = 0;
	/* ERROR */
	return !uptodate;
}

enum { ORDINARY, RETRY, BLOCK0, BLOCK1, FAST0, FAST1, BOTHFAST, DEGRADED,
       RECOVERY, RESYNC, SLOW, BOTH_SLOW, ABSENT, FAULT, PARTIAL, PREFIX,
       BOTH_BAD, MIXED_BAD, PART_SYNC, REPLACEMENT, SSD, OUTSIDE };
unsigned probe(int kind, int seq, int busy, int req, int limit, int spread, int len_in)
{
	struct mddev md = {.raid_disks=2, .gendisk=1, .reshape_position=MaxSector,
			   .resync_offset=MaxSector};
	struct r1conf c = {.mddev=&md, .raid_disks=2};
	struct r1bio request = {.mddev=&md, .sector=(1u<<21), .sectors=len_in, .state=1};
	struct r1bio *r1_bio = &request;
	struct bio op = {.bi_opf=req}, *read_bio=&op;
	for (int i=0; i<4; i++) {
		r[i]=(struct md_rdev){.flags=BIT(In_sync), .raid_disk=i,
				      .nr_pending=(busy>>i)&1};
		c.mirrors[i]=(struct raid1_info){.rdev=i<2 ? r+i : NULL, .seq_start=request.sector-spread,
					.next_seq_sect=(seq & BIT(i)) ? request.sector : 2048};
	}
	switch (kind) {
	case BLOCK0: request.bios[0]=IO_BLOCKED; break;
	case BLOCK1: request.bios[1]=IO_BLOCKED; break;
	case FAST0: set_bit(FailFast,&r[0].flags); break;
	case FAST1: set_bit(FailFast,&r[1].flags); break;
	case BOTHFAST: for (int i=0;i<2;i++) set_bit(FailFast,&r[i].flags); break;
	case DEGRADED: md.degraded=1; c.mirrors[1].rdev=NULL; break;
	case RECOVERY: md.recovery=1; break;
	case RESYNC: md.resync_offset=request.sector; break;
	case SLOW: set_bit(WriteMostly,&r[1].flags); break;
	case BOTH_SLOW: for (int i=0;i<2;i++) set_bit(WriteMostly,&r[i].flags); break;
	case ABSENT: c.mirrors[0].rdev=NULL; break;
	case FAULT: set_bit(Faulty,&r[0].flags); break;
	case PARTIAL: case PREFIX: case BOTH_BAD: case MIXED_BAD: case OUTSIDE:
		r[0].badblocks.count=1;
		r[0].badblocks.start=kind==OUTSIDE ? 1024 : request.sector+(kind==BOTH_BAD ? 0 : 32);
		r[0].badblocks.len=request.sectors;
		if (kind!=PARTIAL && kind!=OUTSIDE) {
			r[1].badblocks=r[0].badblocks;
			if (kind==PREFIX) r[1].badblocks.start=request.sector+64;
			if (kind==MIXED_BAD) set_bit(WriteMostly,&r[1].flags);
		}
		break;
	case PART_SYNC: clear_bit(In_sync,&r[1].flags); break;
	case REPLACEMENT: c.mirrors[2].rdev=r+2; break;
	case SSD: c.nonrot_disks=2;
		for (int i=0;i<2;i++) { set_bit(Nonrot,&r[i].flags); r[i].bdev=1; }
		break;
	}
	/* CONFIG */
	int len=0;
	int disk=read_balance(&c,r1_bio,&len/* RETRY */);
	if (disk<0) return 0;
	struct raid1_info *mirror=&c.mirrors[disk];
	assert(r[disk].nr_pending==((busy>>disk)&1)+1);
	assert(mirror->next_seq_sect==request.sector+len);
	/* SUBMIT */
	int again=fail(&c,r1_bio,mirror->rdev,read_bio);
	return (disk+1) | (request.state<<3) | (!!(op.bi_opf&MD_FAILFAST)<<4)
		| (again<<5) | (len<<6);
}
