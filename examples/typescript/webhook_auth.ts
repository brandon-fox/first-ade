// @axiom
// @mode safeint
// @requires nowSec >= 0 && nowSec <= 2000000000 && tsSec >= 0 && tsSec <= 2000000000
// @requires windowSec >= 0 && windowSec <= 3600
// @ensures !result || (tsSec <= nowSec && nowSec - tsSec <= windowSec)
export function acceptWebhook(nowSec: number, tsSec: number, windowSec: number): boolean {
    return tsSec <= nowSec && nowSec - tsSec <= windowSec;
}

// @axiom
// @requires a >= 0n && b >= 0n
// @ensures result == a + b && result >= a
export function addSnowflake(a: bigint, b: bigint): bigint {
    return a + b;
}

// @axiom
// @requires a == -7n && b == 2n
// @ensures result == -3n
export function truncDivBig(a: bigint, b: bigint): bigint {
    return a / b;
}
