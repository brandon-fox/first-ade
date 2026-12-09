// @axiom
// @param price: number
// @param discount: number
// @mode safeint
// @requires price >= 0 && price <= 1000000 && discount >= 0 && discount <= price
// @ensures result >= 0 && result <= price
function applyDiscount(price, discount) {
    return price - discount;
}
