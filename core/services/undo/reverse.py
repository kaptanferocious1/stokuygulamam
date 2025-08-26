def is_out_type(code: str) -> bool | None:
    c = (code or "").strip().lower()
    mapping = {
        "in": False, "out": True,
        "prod_in": False, "prod_out": True,
        "transfer_in": False, "transfer_out": True,
        "return": False,
        "waste": True,
        "adj": None,
        "undo": None, "geri al": None, "geri_al": None,
    }
    if c in mapping:
        return mapping[c]
    if c.endswith("_in"):
        return False
    if c.endswith("_out"):
        return True
    return None

def reverse_type(code: str) -> str:
    c = (code or "").strip().lower()
    pairs = {
        "in": "out", "out": "in",
        "prod_in": "prod_out", "prod_out": "prod_in",
        "transfer_in": "transfer_out", "transfer_out": "transfer_in",
        "return": "out",
        "waste": "in",
        "undo": "undo", "geri al": "undo", "geri_al": "undo",
        "adj": "adj",
    }
    if c in pairs:
        return pairs[c]
    if c.endswith("_in"):
        return c[:-3] + "_out"
    if c.endswith("_out"):
        return c[:-4] + "_in"
    return "out"
