from __future__ import annotations

import types
from collections.abc import Callable
from typing import TYPE_CHECKING

from fluxly.core.node.node import Node

if TYPE_CHECKING:
    from fluxly.core.workflow.workflow import Workflow


def rebind_cloned_workflow(original: Workflow, cloned: Workflow) -> None:
    mapping: dict[int, object] = {
        id(original): cloned,
        id(original._graph): cloned._graph,
    }
    for name, node in original._graph.nodes.items():
        mapping[id(node)] = cloned._graph.nodes[name]

    for edge in cloned._graph.edges:
        if edge.condition is not None:
            edge.condition = _rebind_callable(edge.condition, mapping)

    _rewire_node_fields(cloned)


def _rewire_node_fields(cloned: Workflow) -> None:
    nodes = cloned._graph.nodes
    for node in nodes.values():
        for field_name in type(node).model_fields:
            value = getattr(node, field_name)
            if not isinstance(value, Node):
                continue
            live = nodes.get(value.name)
            if live is not None and live is not value:
                setattr(node, field_name, live)


def _rebind_callable(fn: Callable[..., bool], mapping: dict[int, object]) -> Callable[..., bool]:
    if isinstance(fn, types.MethodType):
        func = _rebind_function(fn.__func__, mapping)
        self_obj = fn.__self__
        target = mapping.get(id(self_obj), self_obj)
        if func is fn.__func__ and target is self_obj:
            return fn
        return types.MethodType(func, target)
    if isinstance(fn, types.FunctionType):
        return _rebind_function(fn, mapping)
    return fn


def _rebind_function(fn: types.FunctionType, mapping: dict[int, object]) -> Callable[..., bool]:
    closure = fn.__closure__
    if not closure:
        return fn

    new_cells: list[types.CellType] = []
    changed = False
    for cell in closure:
        try:
            contents = cell.cell_contents
        except ValueError:
            new_cells.append(cell)
            continue
        replacement = mapping.get(id(contents))
        if replacement is None:
            new_cells.append(cell)
            continue
        new_cells.append(_make_cell(replacement))
        changed = True

    if not changed:
        return fn

    rebound = types.FunctionType(
        fn.__code__,
        fn.__globals__,
        fn.__name__,
        fn.__defaults__,
        tuple(new_cells),
    )
    rebound.__kwdefaults__ = fn.__kwdefaults__
    rebound.__annotations__ = dict(getattr(fn, "__annotations__", {}))
    rebound.__qualname__ = fn.__qualname__
    return rebound


def _make_cell(value: object) -> types.CellType:
    closure = (lambda: value).__closure__
    if closure is None:
        raise RuntimeError("Failed to allocate a closure cell")
    return closure[0]
