; @axiom escrow_conservation
(declare-const buyer Int)
(declare-const seller Int)
(declare-const amount Int)
(assert (>= buyer 0))
(assert (>= seller 0))
(assert (> amount 0))
(assert (<= amount buyer))
; @goal
(assert (not (and (>= (- buyer amount) 0)
                  (= (+ (- buyer amount) (+ seller amount)) (+ buyer seller)))))

; @axiom quorum_intersection
(declare-const n Int)
(declare-const q1 Int)
(declare-const q2 Int)
(assert (>= n 1))
(assert (> (* q1 2) n))
(assert (> (* q2 2) n))
; @goal
(assert (not (> (+ q1 q2) n)))

; @axiom bv32_mask_bounds
(declare-const x (_ BitVec 32))
; @goal
(assert (not (bvule (bvand x #x000000ff) #x000000ff)))
