/* Lab only. Use the existing synthetic volume as the allowlist. */
static bool rr_volume_ok(struct readahead_control *rac, unsigned long nominal)
{
	struct inode *inode = rac->mapping->host;

	return rac->file && S_ISREG(inode->i_mode) &&
		inode->i_sb->s_dev == MKDEV(MD_MAJOR, 0) &&
		nominal == 32 && READ_ONCE(inode_to_bdi(inode)->ra_pages) == 32 &&
		!(READ_ONCE(rac->file->f_mode) & (FMODE_RANDOM | FMODE_NOREUSE));
}
