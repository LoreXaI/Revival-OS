"""Generate stand-alone alternatives and a guest-only, instrumented comparison."""
import hashlib
from pathlib import Path
import sys
HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'raid1-read-03b'))
from compact import render, sub

def change(text, variant):
    trial = variant == 'trial'
    if variant not in ('trial','guarded','allocator'):
        raise ValueError(variant)
    s = render(text, trial)
    key = '(nr_free_pages() < READ_ONCE(totalreserve_pages) + 256 &&'
    if variant=='allocator':
        i = s.index(' ||\n\t\t    '+key)
        j = s.index('NR_WRITEBACK)))',i)+len('NR_WRITEBACK))')
        s=s[:i]+s[j:]
    if trial:
        i = s.index(key, s.index('static noinline unsigned int rr_step('))
        s=s[:i]+s[i:].replace(key,'(v3_mode != 10 && '+key[1:],1)
        s=sub(s,'if (a[0] != 8 &&','if ((a[0] < 8 || a[0] > 14) &&')
        s=sub(s,'if (v3_mode == 8) {','if (v3_mode >= 8) {')
        s=sub(s,'READ_ONCE(v3_mode) == 8','READ_ONCE(v3_mode) >= 8')
        s=sub(s,'v3_pin = pin;', '''memset(&rc, 0, sizeof(rc));
			bitmap_zero(rc_extra, RC_PAGES);
			WRITE_ONCE(rc_mapping, pin->f_mapping);
			v3_pin = pin;''')
        s=sub(s,'if (reader)\n\t\tfput(reader);','WRITE_ONCE(rc_mapping, NULL);\n\tif (reader)\n\t\tfput(reader);')
        s=sub(s,'if (n < len)','''if (n == sizeof(rc))
		return copy_to_user(p, &rc, sizeof(rc)) ? -EFAULT : sizeof(rc);
	if (n < len)''')
    # Preserve the exported ABI. Only COMPACT can pass a nonzero policy.
    sig='void page_cache_ra_unbounded(struct readahead_control *ractl,\n\t\tunsigned long nr_to_read, unsigned long lookahead_size)'
    kind='unsigned int variant' if trial else 'bool opportunistic'
    flag='variant >= 9' if trial else 'opportunistic'
    s=sub(s,'/**\n * page_cache_ra_unbounded -', (HERE.joinpath('watch.inc').read_text() if trial else '')+'static '+sig.replace('page_cache_ra_unbounded','ra_submit')[:-1]+', '+kind+');\n\n/**\n * page_cache_ra_unbounded -')
    s=sub(s,'\n'+sig+'\n{','\n'+sig+'''
{
	ra_submit(ractl, nr_to_read, lookahead_size, 0);
}
EXPORT_SYMBOL_GPL(page_cache_ra_unbounded);

static '''+sig.replace('page_cache_ra_unbounded','ra_submit')[:-1]+', '+kind+')\n{')
    s=sub(s,'}\nEXPORT_SYMBOL_GPL(page_cache_ra_unbounded);\n\n/*\n * do_page_cache_ra()', '}\n\n/*\n * do_page_cache_ra()')
    s=sub(s,'static void do_'+sig[5:].replace('page_cache_ra_unbounded','page_cache_ra'),
          'static void do_'+sig[5:].replace('page_cache_ra_unbounded','page_cache_ra')[:-1]+', '+kind+')')
    s=sub(s,'page_cache_ra_unbounded(ractl, nr_to_read, lookahead_size);',
          'ra_submit(ractl, nr_to_read, lookahead_size, '+kind.split()[-1]+');')
    for args in ('this_chunk, 0','ra->size, ra->async_size','req_count, 0','step, 32'):
        arg=('READ_ONCE(v3_mode)' if trial else 'true') if args=='step, 32' else '0'
        s=sub(s,'do_page_cache_ra(ractl, '+args+');','do_page_cache_ra(ractl, '+args+', '+arg+');')
    key='\t\tfolio = filemap_alloc_folio(gfp_mask,\n\t\t\t\t\t    mapping_min_folio_order(mapping));'
    s=sub(s,key,'''		/* Preserve the native prefix, including after resident holes. */
		if ('''+flag+''' && i >= 32)
			gfp_mask &= ~__GFP_DIRECT_RECLAIM;
'''+key)
    if not trial:
        return s
    s=sub(s,'\t\tif (folio && !xa_is_value(folio)) {','''		if (folio && !xa_is_value(folio)) {
			if (variant >= 8) {
				rc.resident += i >= 32;
				rc.mark_present += i == mark;
			}''')
    s=sub(s,key,'''		if (variant >= 8 && i >= 32) {
			rc.denied += !(gfp_mask & __GFP_DIRECT_RECLAIM);
			if (!rc.injected && nr_to_read == 128 &&
			    ((variant == 11 && i == 32) || (variant == 12 && i == 80) ||
			     (variant == 13 && i == 100))) {
				rc.injected++;
				rc.alloc_fail++;
				break;
			}
		}
'''+key)
    s=sub(s,'''		if (!folio)
			break;

		ret = filemap_add_folio(mapping, folio, index + i, gfp_mask);''','''		if (!folio) {
			if (variant >= 8) {
				rc.base_fail += i < 32;
				rc.alloc_fail += i >= 32;
			}
			break;
		}
		if (variant == 14 && !rc.injected && nr_to_read == 128 && i == 64) {
			rc.injected++;
			ret = -ENOMEM;
		} else
			ret = filemap_add_folio(mapping, folio, index + i, gfp_mask);''')
    s=sub(s,'\t\t\tif (ret == -ENOMEM)\n\t\t\t\tbreak;', '''			if (ret == -ENOMEM) {
				if (variant >= 8) {
					rc.base_fail += i < 32;
					rc.add_fail += i >= 32;
				}
				break;
			}''')
    s=sub(s,'\t\tif (i == mark)\n\t\t\tfolio_set_readahead(folio);','''		if (variant >= 8) {
			rc.mark_set += i == mark;
			if (i < 32)
				rc.base++;
			else if (index + i - RC_BASE < RC_PAGES) {
				set_bit(index + i - RC_BASE, rc_extra);
				rc.added++;
			}
		}
		if (i == mark)
			folio_set_readahead(folio);''')
    s=sub(s,'\t/*\n\t * Now start the IO.', '''	if (variant >= 8) {
		rc.short_window += i < nr_to_read;
		rc.full_window += i >= nr_to_read;
		rc.before += i >= 32 && i < nr_to_read && i <= mark;
		rc.after += i < nr_to_read && i > mark;
	}
	/*
	 * Now start the IO.''')
    s=sub(s,key, "\t\trr_scope(mapping, variant < 8 ? 0 : (i < 32 ? 1 : 2));\n"+key)
    s=sub(s,'if (!folio) {\n\t\t\tif (variant >= 8)', 'if (!folio) {\n\t\t\trr_scope(mapping, -1);\n\t\t\tif (variant >= 8)')
    s=sub(s,'if (variant == 14', 'if (variant >= 8 && i >= 32)\n\t\t\trr_scope(mapping, 3);\n\t\tif (variant == 14')
    s=sub(s,'ret = filemap_add_folio(mapping, folio, index + i, gfp_mask);', 'ret = filemap_add_folio(mapping, folio, index + i, gfp_mask);\n\t\trr_scope(mapping, -1);')
    return s

def observe(f):
    if hashlib.sha256(f.encode()).hexdigest()!='2e04581da2ab2538601716d8262078a90b059d078dadf03c020caa22f0e7a3df':
        raise ValueError('filemap')
    f=sub(f,'int filemap_add_folio(struct address_space *mapping, struct folio *folio,','extern void rr_observe(struct address_space *, pgoff_t, bool);\nint filemap_add_folio(struct address_space *mapping, struct folio *folio,')
    f=sub(f,'\t\tWARN_ON_ONCE(folio_test_active(folio));','\t\trr_observe(mapping, index, false);\n\t\tWARN_ON_ONCE(folio_test_active(folio));')
    f=sub(f,'already_read += copied;', 'if (copied)\n\t\t\t\trr_observe(mapping, folio->index, true);\n\t\t\talready_read += copied;')
    f=sub(f,'static int filemap_create_folio(', 'extern void rr_scope(struct address_space *, int);\nstatic int filemap_create_folio(')
    f=sub(f,'err = filemap_create_folio(filp, mapping, iocb->ki_pos, fbatch);','rr_scope(mapping, 4);\n\t\terr = filemap_create_folio(filp, mapping, iocb->ki_pos, fbatch);\n\t\trr_scope(mapping, -1);')
    return sub(f,'total_spliced += n;', 'rr_observe(in->f_mapping, folio->index, true);\n\t\t\ttotal_spliced += n;')

if __name__=='__main__':
    root=Path(sys.argv[1])
    path=root/'source/mm/readahead.c'
    assert not path.is_symlink() and path.stat().st_nlink==1
    code=change((root/'original.c').read_text(), 'trial')
    other=path.with_name('filemap.c')
    if other.is_symlink():
        (root/'filemap.orig').write_bytes(other.read_bytes())
        other.unlink()
    assert not other.exists() or other.stat().st_nlink==1
    other.write_text(observe((root/'filemap.orig').read_text()))
    alloc=path.with_name('page_alloc.c')
    if alloc.is_symlink():
        (root/'page_alloc.orig').write_bytes(alloc.read_bytes())
        alloc.unlink()
    assert not alloc.exists() or alloc.stat().st_nlink==1
    base=(root/'page_alloc.orig').read_text()
    assert hashlib.sha256(base.encode()).hexdigest()=='a4f1cd1b2f51e7d71f22fe244e6fa91da38a70f77a9f0ca93891c89d02d730c8'
    alloc.write_text(sub(base,'progress = try_to_free_pages(ac->zonelist, order, gfp_mask,','{ extern void rr_direct(void); rr_direct(); }\n\tprogress = try_to_free_pages(ac->zonelist, order, gfp_mask,'))
    path.write_text(code)
