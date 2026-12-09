// @axiom
// @mode safeint
// @requires subtotal >= 0 && subtotal <= 100000000 && discountBps >= 0 && discountBps <= 5000
// @requires feeCents >= 0 && feeCents <= 50000
// @ensures result >= 0 && result <= subtotal + feeCents
export function computeCheckoutSafeInt(
    subtotal: number,
    discountBps: number,
    feeCents: number,
): number {
    const net: number = subtotal - Math.trunc((subtotal * discountBps) / 10000);
    return net + feeCents;
}

// @axiom
// @mode safeint
// @requires cents >= 0 && cents <= 9007199254740991
// @ensures result > cents
export function incCentsBuggySafeInt(cents: number): number {
    return cents + 1;
}
