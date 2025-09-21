import ast

ALLOWED_NODES = {
    ast.Expression, ast.BoolOp, ast.BinOp, ast.UnaryOp, ast.Compare,
    ast.Name, ast.Load, ast.Constant, ast.Subscript, ast.Attribute,
    ast.And, ast.Or, ast.NotEq, ast.Eq, ast.Gt, ast.GtE, ast.Lt, ast.LtE,
    ast.In, ast.NotIn, ast.Is, ast.IsNot
}

SAFE_NAMES = {"True": True, "False": False, "None": None}

class UnsafeExpression(Exception):
    pass

def _check_node(node):
    if type(node) not in ALLOWED_NODES:
        raise UnsafeExpression(f"Disallowed node: {type(node).__name__}")
    for child in ast.iter_child_nodes(node):
        _check_node(child)

def eval_condition(expr: str, data: dict) -> bool:
    if not expr:
        return True
    tree = ast.parse(expr, mode="eval")
    _check_node(tree)
    compiled = compile(tree, "<cond>", "eval")
    scope = {**SAFE_NAMES, **data}
    return bool(eval(compiled, {"__builtins__": {}}, scope))