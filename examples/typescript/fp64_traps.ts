// @axiom
// @mode fp64
// @ensures result >= 0
export function clampNaiveFp64(amount: number): number {
    if (amount < 0) {
        return 0;
    }
    return amount;
}

// @axiom
// @mode fp64
// @requires Number.isFinite(amount)
// @ensures result >= 0
export function clampSafeFp64(amount: number): number {
    if (amount < 0) {
        return 0;
    }
    return amount;
}

// @axiom
// @mode fp64
// @requires x == 0
// @ensures result
export function negZeroIdentityCheck(x: number): boolean {
    return Object.is(x, 0);
}

// @axiom
// @mode fp64
// @requires x == 0.1 && y == 0.2
// @ensures result == 0.3
export function addTenthDecimalBuggy(x: number, y: number): number {
    return x + y;
}
