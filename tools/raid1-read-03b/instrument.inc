			spin_lock(&v3_lock);
			if (v3_mode >= 5 && v3_pin && file_inode(v3_pin) == ractl->mapping->host) {
				v3_hits++;
				why = rr_decide(ractl, req_count, credit);
				if (why == RR_GO) {
					if (!v3_grants++)
						v3_first = index;
					else if (index > v3_stat.last) {
						u32 gap = index - v3_stat.last;
						v3_stat.maxgap = max(v3_stat.maxgap, gap);
						if (gap > 128)
							v3_stat.resumes++;
					}
					v3_stat.last = index;
					v3_stat.small += ra->size == 32;
					atomic_inc(&v3_active);
					rr_trial = v3_mode;
					max_pages = 128;
				}
				v3_stat.low += why == RR_LOW;
				v3_stat.md += why == RR_MD;
				v3_stat.busy += why == RR_BUSY;
				v3_stat.rejected += why == RR_BREAK;
				v3_breaks += why == RR_BREAK;
			}
			spin_unlock(&v3_lock);
