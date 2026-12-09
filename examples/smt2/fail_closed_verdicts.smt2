; @axiom refuted_off_by_one
(declare-const x Int)
(assert (>= x 0))
; @goal
(assert (not (> x 0)))

; @axiom vacuous_contradiction
(declare-const y Int)
(assert (> y 10))
(assert (< y 5))
; @goal
(assert (not (>= y 0)))

; @axiom proved_triangle_ineq
(declare-const a Int)
(declare-const b Int)
(assert (>= a 0))
(assert (>= b 0))
; @goal
(assert (not (>= (+ a b) a)))
