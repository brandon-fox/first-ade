# @axiom
# @requires sep == os.sep
# @ensures result == False
def reject_sep_posix_only(sep: str) -> bool:
    if sep == "/":
        return False
    return True


# @axiom
# @requires sep == os.sep
# @ensures result == False
def reject_sep_portable(sep: str) -> bool:
    if sep == "/" or sep == "\\":
        return False
    return True


# @axiom
# @requires eol == os.linesep
# @ensures result == True
def accept_eol_lf_only(eol: str) -> bool:
    if eol == "\n":
        return True
    return False


# @axiom
# @requires eol == os.linesep
# @ensures result == True
def accept_eol_portable(eol: str) -> bool:
    if eol == "\n" or eol == "\r\n":
        return True
    return False
