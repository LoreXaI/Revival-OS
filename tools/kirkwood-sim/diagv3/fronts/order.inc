/* Guest test only. Change only between drained doses, never on a target. */
#include <linux/moduleparam.h>
static unsigned int v3_order;
module_param(v3_order, uint, 0600);

static void v3_submit(struct readahead_control *rac)
{
	unsigned int mode = READ_ONCE(v3_order);
	pgoff_t base = readahead_index(rac);
	struct blk_plug plug;
	unsigned int i;

	if (!mode || mode > 4 || mapping_min_folio_order(rac->mapping)) {
		do_page_cache_ra(rac, 256, 32);
		return;
	}
	if (mode > 2)
		blk_start_plug(&plug);
	for (i = 0; i < 4; i++) {
		unsigned int part = i;
		pgoff_t at;

		if ((mode == 2 || mode == 3) && (i == 1 || i == 2))
			part = 3 - i;
		at = base + 64 * part;
		{
			DEFINE_READAHEAD(piece, rac->file, rac->ra, rac->mapping, at);

			if (READ_ONCE(rac->ra->ra_pages) != 32)
				break;
			do_page_cache_ra(&piece, 64, part == 3 ? 32 : 0);
			/* Don't run ahead of a short allocation or a shrinking file. */
			if (readahead_index(&piece) != at + 64)
				break;
		}
	}
	if (mode > 2)
		blk_finish_plug(&plug);
}
