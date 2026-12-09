package ring

// @axiom
// @requires idx >= 0 && idx < cap && cap >= 1 && cap <= 1000000
// @ensures result >= 0 && result < cap
func NextSlot(idx int64, cap int64) int64 {
	next := idx + 1
	if next >= cap {
		return 0
	}
	return next
}

// @axiom
// @requires idx >= 0 && idx < cap && cap >= 1 && cap <= 1000000
// @ensures result >= 0 && result < cap
func NextSlotBuggy(idx int64, cap int64) int64 {
	return (idx + 1) % (cap * 2)
}
