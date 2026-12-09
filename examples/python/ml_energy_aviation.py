import icontract


@icontract.require(
    lambda primary_pct, canary_pct, cost, budget: (
        0 <= primary_pct <= 100
        and 0 <= canary_pct <= 100
        and primary_pct + canary_pct <= 100
        and cost >= 0
        and budget >= 0
    )
)
@icontract.ensure(
    lambda primary_pct, canary_pct, cost, budget, result: (
        result[0] >= 0 and primary_pct + canary_pct + result[0] == 100 and (not result[1] or cost <= budget)
    )
)
def route_inference(primary_pct: int, canary_pct: int, cost: int, budget: int) -> tuple[int, bool]:
    """Guarantee 100% traffic conservation and strict cost-ceiling budget admission."""
    fallback_pct = 100 - primary_pct - canary_pct
    return fallback_pct, cost <= budget


@icontract.require(lambda a, b, amt: a >= 0 and b >= 0 and amt >= 0)
@icontract.ensure(
    lambda a, b, amt, result: (
        result[0] >= 0 and result[1] >= 0 and result[0] + result[1] == a + b and (result[2] == (amt > 0 and amt <= a))
    )
)
def post_ledger_entry(a: int, b: int, amt: int) -> tuple[int, int, bool]:
    """Double-entry accounting conservation with fail-closed overdraft protection."""
    if amt <= 0 or amt > a:
        return a, b, False
    return a - amt, b + amt, True
