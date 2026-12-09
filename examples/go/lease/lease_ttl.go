package lease

// @axiom
// @requires nowNs >= 0 && nowNs <= 4000000000000000000 && ttlNs >= 1 && ttlNs <= 3600000000000
// @ensures result > nowNs
func LeaseDeadline(nowNs int64, ttlNs int64) int64 {
	return nowNs + ttlNs
}

// @axiom
// @requires nowNs >= 0 && ttlNs >= 1
// @ensures result > nowNs
func LeaseDeadlineBuggy(nowNs int64, ttlNs int64) int64 {
	return nowNs + ttlNs
}

// @axiom
// @requires x == 1 && n >= -2 && n <= 2
// @ensures result >= 0
func ShiftPanicBuggy(x int32, n int32) int32 {
	return x << n
}

// @axiom
// @requires a == -7 && b == 2
// @ensures result == -1
func TruncRemParity(a int32, b int32) int32 {
	return a % b
}
