/* SPDX-License-Identifier: GPL-2.0-only
 * Per-pool one-way notification rules, corresponding to upstream binder_alloc.c.
 * Call with the allocator mutex held. No global state, waits or new allocations.
 */
#ifndef CTC_BINDER_ASYNC_STATE_H
#define CTC_BINDER_ASYNC_STATE_H
struct ctc_async_state {
	bool reported;
};

static inline bool ctc_async_needs_count(struct ctc_async_state *state,
					size_t capacity, size_t available)
{
	if (available >= capacity / 10) {
		state->reported = false;
		return false;
	}
	return !state->reported;
}

static inline bool ctc_async_report(struct ctc_async_state *state,
				    size_t capacity, size_t count, size_t bytes)
{
	if (!state->reported && (count > 50 || bytes > capacity / 4)) {
		state->reported = true;
		return true;
	}
	return false;
}
#endif

