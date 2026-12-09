package quota

// @axiom
// @requires used >= 0 && used <= 2147483640 && delta >= 1 && delta <= 100
// @ensures result > used
func Exceeds32BitQuota(used int, delta int) int {
	return used + delta
}

// @axiom
// @requires used >= 0 && used <= 2147483640 && delta >= 1 && delta <= 100
// @ensures result > used
func SafeInt64Quota(used int64, delta int64) int64 {
	return used + delta
}
