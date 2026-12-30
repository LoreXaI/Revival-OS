/* SPDX-License-Identifier: GPL-2.0 */
/* Inputs are sampled with interrupts off at the native restart boundary.
 * Reasons are not mutually exclusive. LEFT counts the current pass. */
#ifndef REVIVAL_DECISION_H
#define REVIVAL_DECISION_H
#define HR_LIMIT_NS 2000000ULL
#define HR_JIFFY 1U
#define HR_ELAPSED 2U
#define HR_RESCHED 4U
#define HR_LAST 8U
#define HR_EMPTY 16U
#define HR_KTHREAD 32U
#define HR_SELECTED 64U
#define HR_REF_AGAIN 128U
#define HR_NS_AGAIN 256U
#define HR_AGAIN 512U
#define HR_FALLBACK 1024U
static inline unsigned int hr_reason(int jiffy_ok, unsigned long long elapsed,
				  int need, int left, unsigned int pending,
				  int daemon, int choose_hr, int valid)
{
	int gate = pending && !need && left > 1;
	int ref = gate && jiffy_ok;
	int ns = gate && elapsed < HR_LIMIT_NS;
	int live = choose_hr && valid;
	return (!jiffy_ok ? HR_JIFFY : 0) |
	       (elapsed >= HR_LIMIT_NS ? HR_ELAPSED : 0) |
	       (need ? HR_RESCHED : 0) | (left <= 1 ? HR_LAST : 0) |
	       (!pending ? HR_EMPTY : 0) | (daemon ? HR_KTHREAD : 0) |
	       (live ? HR_SELECTED : 0) | (ref ? HR_REF_AGAIN : 0) |
	       (ns ? HR_NS_AGAIN : 0) | ((live ? ns : ref) ? HR_AGAIN : 0) |
	       (!valid ? HR_FALLBACK : 0);
}
#endif
