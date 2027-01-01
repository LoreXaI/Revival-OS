		if (!order && ractl->file && ra == &ractl->file->f_ra) {
			unsigned int credit = READ_ONCE(ra->seq_pages);
			enum rr_reason why = RR_BREAK;

@DECIDE@
			if (credit & RR_OWN)
				ra->size = min_t(unsigned long, ra->size, max_pages);
			WRITE_ONCE(ra->seq_pages, why == RR_GO ? RR_READY | RR_OWN :
				   why == RR_TRAIN ? credit + 32 : 0);
		}
