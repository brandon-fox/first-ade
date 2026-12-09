# @axiom
# @requires a == 7 and b == -2
# @ensures result == -4
def floor_div_pos_neg(a: int, b: int) -> int:
    return a // b


# @axiom
# @requires a == -7 and b == 2
# @ensures result == 1
def floor_mod_neg_pos(a: int, b: int) -> int:
    return a % b


# @axiom
# @requires h >= -1000 and h <= 1000 and n >= 1 and n <= 1024
# @ensures result >= 0 and result < n
def portable_bucket(h: int, n: int) -> int:
    return ((h % n) + n) % n
