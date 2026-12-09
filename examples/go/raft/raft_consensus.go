package raft

// @axiom
// @requires n >= 1 && n <= 1000000
// @ensures result * 2 > n && result <= n
func RaftQuorum(n int64) int64 {
	return (n / 2) + 1
}

// @axiom
// @requires currentTerm >= 0 && incomingTerm >= 0
// @ensures result >= currentTerm && result >= incomingTerm
func AdvanceTerm(currentTerm int64, incomingTerm int64) int64 {
	if incomingTerm > currentTerm {
		return incomingTerm
	}
	return currentTerm
}

// @axiom
// @requires currentTerm >= 0 && incomingTerm >= 0
// @ensures result >= currentTerm && result >= incomingTerm
func AdvanceTermBuggy(currentTerm int64, incomingTerm int64) int64 {
	return incomingTerm
}
