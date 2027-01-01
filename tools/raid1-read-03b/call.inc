		if (!order && ractl->file && ra == &ractl->file->f_ra) {
			unsigned int credit = READ_ONCE(ra->seq_pages);
			enum rr_reason why = RR_BREAK;

@DECIDE@
			if (credit & RR_OWN)
				ra->size = min_t(unsigned long, ra->size, max_pages);
			WRITE_ONCE(ra->seq_pages, why == RR_GO ? RR_READY | RR_OWN :
				   why == RR_TRAIN ? credit + 32 :
				   why == RR_BREAK && @RECOVER@ && ra->ra_pages == 32 &&
				   req_count <= 32 && (ra->size < 32 ||
				   index < ((u64)ra->prev_pos >> PAGE_SHIFT)) &&
				   !(ractl->file->f_mode & (FMODE_RANDOM | FMODE_NOREUSE | FMODE_WRITE)) ?
				   rr_left(ra, index, true) : 0);
		}
