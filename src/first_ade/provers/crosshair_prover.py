"""Fail-closed CrossHair + Z3 prover backend."""

from __future__ import annotations

import ast
import collections
import enum
import functools
import hashlib
import importlib.util
import inspect
import linecache
import math
import sys
import time
import typing
import weakref
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import (
    AsyncGeneratorType,
    BuiltinFunctionType,
    ClassMethodDescriptorType,
    CoroutineType,
    DynamicClassAttribute,
    FunctionType,
    GetSetDescriptorType,
    MappingProxyType,
    MemberDescriptorType,
    MethodDescriptorType,
    MethodType,
    MethodWrapperType,
    ModuleType,
    TracebackType,
    WrapperDescriptorType,
)
from typing import Any

import crosshair.core as cc
import crosshair.core_and_libs as _cl  # noqa: F401  # registers CrossHair opcode patches
from crosshair.condition_parser import get_doc_lines, parse_sections
from crosshair.options import AnalysisKind, AnalysisOptionSet
from crosshair.statespace import AnalysisMessage, MessageType

from first_ade.ports import AxiomResult, VerdictStatus

_REFUTED_STATES = frozenset({MessageType.POST_FAIL, MessageType.EXEC_ERR, MessageType.POST_ERR})
_UNKNOWN_STATES = frozenset({MessageType.CANNOT_CONFIRM, MessageType.SYNTAX_ERR, MessageType.IMPORT_ERR})


def _validate_timeout(value: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("Timeouts must be positive finite numbers.")
    try:
        numeric = float(value)
    except OverflowError as exc:
        raise ValueError("Timeouts must be positive finite numbers.") from exc
    if not math.isfinite(numeric) or numeric <= 0:
        raise ValueError("Timeouts must be positive finite numbers.")
    return numeric


_MAX_UNWRAP_DEPTH = 256
_MAX_UNWRAP_NODES = 1024
_MAX_CLASS_SCAN_MEMBERS = 16_384
_MAX_MEMBER_UNWRAP_DEPTH = 16
_CO_ASYNC_MASK = inspect.CO_COROUTINE | inspect.CO_ASYNC_GENERATOR
# CrossHair's CompositeTracer claims sys.monitoring tool ID 4; avoid 4 entirely.
_MONITOR_TOOL_IDS: tuple[int, ...] = (3, 2, 5, 1, 0)
_BUILTIN_DESCRIPTOR_TYPES = (BuiltinFunctionType, WrapperDescriptorType, MethodWrapperType)
_FAST_NON_BUILTIN_C_TYPES = (
    WrapperDescriptorType,
    MethodWrapperType,
    MethodDescriptorType,
    ClassMethodDescriptorType,
)
_FAST_C_CALLABLE_TYPES = (
    BuiltinFunctionType,
    WrapperDescriptorType,
    MethodWrapperType,
    MethodDescriptorType,
    ClassMethodDescriptorType,
)
_STANDARD_BINDING_GETTERS = (
    FunctionType.__get__,
    staticmethod.__get__,
    classmethod.__get__,
    functools.partialmethod.__get__,
    functools.singledispatchmethod.__get__,
    MethodDescriptorType.__get__,
    ClassMethodDescriptorType.__get__,
    MemberDescriptorType.__get__,
    GetSetDescriptorType.__get__,
)
_DYNAMIC_CLASS_ATTR_GETTERS = (
    DynamicClassAttribute.__get__,
    enum.property.__get__,
)
_CLASS_CALL_DUNDERS = ("__new__", "__init__", "__bool__", "__len__")
_SYNC_MAGIC_DUNDERS = ("__bool__", "__len__", "__eq__", "__ne__", "__lt__", "__le__", "__gt__", "__ge__")
_CLASS_RUNTIME_DUNDERS = (
    "__new__",
    "__init__",
    "__bool__",
    "__len__",
    "__eq__",
    "__ne__",
    "__lt__",
    "__le__",
    "__gt__",
    "__ge__",
)
_MISSING = object()
_ASYNC_AXIOM_REASON = "Async coroutine axioms are not supported for symbolic execution."
_ASYNC_CONTRACT_REASON = "Async coroutine contract predicates or snapshots are not supported for symbolic execution."
_WEAKREF_PROXY_REASON = "Weakref proxy callables are not supported for symbolic execution."
_OPAQUE_DESCRIPTOR_REASON = "Dynamic descriptor on class special method is not supported for symbolic execution."
_CYCLIC_WRAPPED_REASON = "Cyclic __wrapped__ decorator chain is not supported for symbolic execution."
_INSPECTION_LIMIT_REASON = "Contract or decorator chain exceeded inspection limit for symbolic execution."
_MONITOR_UNAVAILABLE_REASON = "Runtime async-execution guard could not acquire a sys.monitoring tool ID."


def _is_stdlib_or_builtin_type(cls: type[Any]) -> bool:
    mod_name = getattr(cls, "__module__", None)
    if not isinstance(mod_name, str) or not mod_name:
        return False
    top_level = mod_name.split(".", 1)[0]
    return top_level == "builtins" or top_level in sys.stdlib_module_names


def _is_icontract_checkers_wrapper(obj: Any) -> bool:
    if not isinstance(obj, FunctionType):
        return False
    checkers_mod = sys.modules.get("icontract._checkers")
    return checkers_mod is not None and obj.__globals__ is checkers_mod.__dict__


def _may_have_pep316_docstring(obj: Any) -> bool:
    if isinstance(obj, FunctionType):
        consts = obj.__code__.co_consts
        return bool(consts) and isinstance(consts[0], str) and bool(consts[0].strip())
    return True


class _InspectionBudget:
    __slots__ = ("remaining",)

    def __init__(self, limit: int = _MAX_UNWRAP_NODES) -> None:
        self.remaining = limit

    def consume(self, count: int = 1) -> bool:
        if self.remaining < count:
            self.remaining = 0
            return False
        self.remaining -= count
        return True


@dataclass(frozen=True, slots=True)
class _CallableInspection:
    is_async: bool
    has_weakref_proxy: bool
    has_opaque_descriptor: bool
    has_cycle: bool
    limit_exceeded: bool
    layers: tuple[Any, ...]


def _is_async_obj(obj: Any) -> bool:
    return (
        inspect.iscoroutinefunction(obj)
        or inspect.isasyncgenfunction(obj)
        or inspect.iscoroutine(obj)
        or inspect.isasyncgen(obj)
    )


def _close_if_coroutine(obj: Any) -> None:
    if inspect.iscoroutine(obj):
        obj.close()


def _append_child(children: list[Any], obj: Any) -> None:
    if not isinstance(obj, weakref.ProxyTypes):
        _close_if_coroutine(obj)
    children.append(obj)


def _inspection_reason(inspection: _CallableInspection, *, is_axiom: bool) -> str | None:
    if inspection.is_async:
        return _ASYNC_AXIOM_REASON if is_axiom else _ASYNC_CONTRACT_REASON
    if inspection.has_weakref_proxy:
        return _WEAKREF_PROXY_REASON
    if inspection.has_opaque_descriptor:
        return _OPAQUE_DESCRIPTOR_REASON
    if inspection.has_cycle:
        return _CYCLIC_WRAPPED_REASON
    if inspection.limit_exceeded:
        return _INSPECTION_LIMIT_REASON
    return None


def _safe_getattr(
    obj: Any,
    name: str,
    default: Any = None,
    *,
    preserve_async: bool = False,
) -> Any:
    """Safely read an attribute without leaking unclosed coroutines from async descriptors."""
    if isinstance(obj, weakref.ProxyTypes):
        return default
    static_val = inspect.getattr_static(obj, name, _MISSING)
    if static_val is not _MISSING:
        if isinstance(static_val, weakref.ProxyTypes):
            return static_val if preserve_async else default
        if isinstance(static_val, property):
            fget = static_val.fget
            if fget is not None and not isinstance(fget, weakref.ProxyTypes) and _is_async_obj(fget):
                _close_if_coroutine(fget)
                return static_val if preserve_async else default
        elif isinstance(static_val, functools.cached_property):
            cfunc = static_val.func
            if not isinstance(cfunc, weakref.ProxyTypes) and _is_async_obj(cfunc):
                _close_if_coroutine(cfunc)
                return static_val if preserve_async else default
        elif isinstance(static_val, DynamicClassAttribute):
            dfget = static_val.fget
            if dfget is not None and not isinstance(dfget, weakref.ProxyTypes) and _is_async_obj(dfget):
                _close_if_coroutine(dfget)
                return static_val if preserve_async else default
        else:
            descr_get = inspect.getattr_static(type(static_val), "__get__", None)
            if descr_get is not None and not isinstance(descr_get, weakref.ProxyTypes) and _is_async_obj(descr_get):
                _close_if_coroutine(descr_get)
                return descr_get if preserve_async else default

    val = getattr(obj, name, default)
    if isinstance(val, weakref.ProxyTypes):
        return val
    if inspect.iscoroutine(val):
        val.close()
        return val if preserve_async else default
    if inspect.isasyncgen(val):
        return val if preserve_async else default
    return val


def _resolve_static_member(
    owner: type[Any],
    attr: str,
    instance: Any,
    *,
    fail_on_opaque_class_descriptor: bool = False,
    fail_on_custom_class_descriptor: bool = False,
) -> tuple[Any, bool]:
    """Resolve an attribute on ``owner`` using CPython's exact ``tp_descr_get`` protocol."""
    member = inspect.getattr_static(owner, attr, None)
    if member is None or isinstance(member, _BUILTIN_DESCRIPTOR_TYPES):
        return None, False
    if isinstance(member, weakref.ProxyTypes):
        return member, False

    # Look up ``__get__`` strictly on ``type(member)`` (never ``member.__dict__`` or unbound class attrs).
    descr_get = inspect.getattr_static(type(member), "__get__", None)
    if descr_get is None:
        return member, False

    if isinstance(member, property) and descr_get is property.__get__:
        if instance is None:
            return member, fail_on_opaque_class_descriptor
        fget = member.fget
        if fget is not None:
            if isinstance(fget, weakref.ProxyTypes):
                return member, False
            if _is_async_obj(fget):
                _close_if_coroutine(fget)
                return member, False

    if isinstance(member, functools.cached_property) and descr_get is functools.cached_property.__get__:
        if instance is None:
            return member, fail_on_opaque_class_descriptor
        cached_func = member.func
        if isinstance(cached_func, weakref.ProxyTypes):
            return member, False
        if _is_async_obj(cached_func):
            _close_if_coroutine(cached_func)
            return member, False

    if isinstance(member, DynamicClassAttribute) and descr_get in _DYNAMIC_CLASS_ATTR_GETTERS:
        if instance is None:
            return member, fail_on_opaque_class_descriptor
        dyn_fget = member.fget
        if dyn_fget is not None:
            if isinstance(dyn_fget, weakref.ProxyTypes):
                return member, False
            if _is_async_obj(dyn_fget):
                _close_if_coroutine(dyn_fget)
                return member, False

    if isinstance(descr_get, weakref.ProxyTypes):
        return descr_get, False
    if _is_async_obj(descr_get):
        _close_if_coroutine(descr_get)
        return descr_get, False
    if isinstance(descr_get, staticmethod):
        sm_func = descr_get.__func__
        if isinstance(sm_func, weakref.ProxyTypes):
            return sm_func, False
        if _is_async_obj(sm_func):
            _close_if_coroutine(sm_func)
            return sm_func, False

    # Matches CPython ``slot_tp_descr_get``: invokes ``descr_get(member, instance, owner)`` directly
    # (works identically for functions, slot wrappers, staticmethod, partial, and callable instances).
    resolved = descr_get(member, instance, owner)
    if not isinstance(resolved, weakref.ProxyTypes):
        _close_if_coroutine(resolved)
    is_opaque = (
        instance is None
        and (fail_on_opaque_class_descriptor or fail_on_custom_class_descriptor)
        and descr_get not in _STANDARD_BINDING_GETTERS
    )
    return resolved, is_opaque


def _append_singledispatch_registry(
    registry: Mapping[Any, Any],
    cur: Any,
    children: list[Any],
    budget: _InspectionBudget,
) -> bool:
    for registered_fn in registry.values():
        if not budget.consume():
            return True
        if registered_fn is not cur:
            _append_child(children, registered_fn)
    return False


def _unwrap_children(cur: Any, budget: _InspectionBudget) -> tuple[list[Any], bool, bool]:
    children: list[Any] = []
    has_opaque_descriptor = False

    if isinstance(cur, (functools.partial, functools.partialmethod)):
        _append_child(children, cur.func)
    if isinstance(cur, functools.singledispatchmethod):
        _append_child(children, cur.func)
        _append_child(children, cur.dispatcher)
    if isinstance(cur, property) and cur.fget is not None:
        _append_child(children, cur.fget)
    if isinstance(cur, functools.cached_property):
        _append_child(children, cur.func)
    if isinstance(cur, DynamicClassAttribute) and cur.fget is not None:
        _append_child(children, cur.fget)

    partialmethod = _safe_getattr(cur, "_partialmethod")
    if isinstance(partialmethod, functools.partialmethod) and partialmethod is not cur:
        _append_child(children, partialmethod)

    register_attr = _safe_getattr(cur, "register")
    register_owner = _safe_getattr(register_attr, "__self__") if register_attr is not None else None
    if isinstance(register_owner, functools.singledispatchmethod) and register_owner is not cur:
        _append_child(children, register_owner)

    closure = _safe_getattr(cur, "__closure__")
    if isinstance(closure, tuple):
        code = _safe_getattr(cur, "__code__")
        freevars = _safe_getattr(code, "co_freevars") if code is not None else None
        is_functools_fn = isinstance(cur, FunctionType) and cur.__globals__ is functools.__dict__
        for idx, cell in enumerate(closure):
            try:
                cell_val = cell.cell_contents
            except ValueError:
                continue
            if isinstance(cell_val, weakref.ProxyTypes):
                continue
            if isinstance(cell_val, (functools.partialmethod, functools.singledispatchmethod)) and cell_val is not cur:
                _append_child(children, cell_val)
            if is_functools_fn and isinstance(freevars, tuple) and idx < len(freevars):
                var_name = freevars[idx]
                if var_name == "registry" and isinstance(cell_val, Mapping):
                    if _append_singledispatch_registry(cell_val, cur, children, budget):
                        return children, has_opaque_descriptor, True
                elif (
                    var_name == "dispatch"
                    and isinstance(cell_val, FunctionType)
                    and cell_val is not cur
                    and cell_val.__globals__ is functools.__dict__
                ):
                    disp_closure = cell_val.__closure__
                    disp_freevars = cell_val.__code__.co_freevars
                    if isinstance(disp_closure, tuple):
                        for d_name, d_cell in zip(disp_freevars, disp_closure, strict=False):
                            if d_name != "registry":
                                continue
                            try:
                                d_val = d_cell.cell_contents
                            except ValueError:
                                continue
                            if isinstance(d_val, weakref.ProxyTypes):
                                continue
                            if isinstance(d_val, Mapping):
                                if _append_singledispatch_registry(d_val, cur, children, budget):
                                    return children, has_opaque_descriptor, True

    registry = _safe_getattr(cur, "registry")
    if isinstance(registry, Mapping) and callable(_safe_getattr(cur, "dispatch")):
        if _append_singledispatch_registry(registry, cur, children, budget):
            return children, has_opaque_descriptor, True

    func_attr = _safe_getattr(cur, "__func__", preserve_async=True)
    if func_attr is not None:
        _append_child(children, func_attr)
    wrapped = _safe_getattr(cur, "__wrapped__", preserve_async=True)
    if wrapped is not None:
        _append_child(children, wrapped)

    if callable(cur):
        bound_call, opaque_call = _resolve_static_member(type(cur), "__call__", cur)
        if opaque_call:
            has_opaque_descriptor = True
        if bound_call is not None:
            _append_child(children, bound_call)

    if isinstance(cur, type):
        for dunder in _CLASS_CALL_DUNDERS:
            resolved, opaque_dunder = _resolve_static_member(
                cur,
                dunder,
                None,
                fail_on_opaque_class_descriptor=True,
            )
            if opaque_dunder:
                has_opaque_descriptor = True
            if resolved is not None:
                _append_child(children, resolved)

    return children, has_opaque_descriptor, False


def _inspect_callable(
    root: Any,
    budget: _InspectionBudget | None = None,
) -> _CallableInspection:
    active: dict[int, Any] = {}
    visited: dict[int, Any] = {}
    layers: list[Any] = []
    is_async = False
    has_weakref_proxy = False
    has_opaque_descriptor = False
    has_cycle = False
    limit_exceeded = False
    active_budget = budget if budget is not None else _InspectionBudget(_MAX_UNWRAP_NODES)

    stack: list[tuple[Any, int, list[Any] | None]] = [(root, 0, None)]
    try:
        while stack:
            node, depth, children = stack.pop()
            node_id = id(node)
            if children is not None:
                active.pop(node_id, None)
                visited[node_id] = node
                continue

            if isinstance(node, weakref.ProxyTypes):
                has_weakref_proxy = True
                continue

            if node_id in active:
                has_cycle = True
                continue
            if node_id in visited:
                continue
            if depth > _MAX_UNWRAP_DEPTH or not active_budget.consume():
                limit_exceeded = True
                break

            active[node_id] = node
            layers.append(node)
            if _is_async_obj(node):
                _close_if_coroutine(node)
                is_async = True

            next_children, children_opaque, children_limit_exceeded = _unwrap_children(node, active_budget)
            if children_opaque:
                has_opaque_descriptor = True
            for child in next_children:
                if isinstance(child, weakref.ProxyTypes):
                    has_weakref_proxy = True
                    continue
                if inspect.iscoroutine(child):
                    child.close()
                    is_async = True
                elif inspect.isasyncgen(child):
                    is_async = True
            if children_limit_exceeded:
                limit_exceeded = True
                break
            stack.append((node, depth, next_children))
            for child in reversed(next_children):
                stack.append((child, depth + 1, None))
    finally:
        for queued_node, _, queued_children in stack:
            if not isinstance(queued_node, weakref.ProxyTypes):
                _close_if_coroutine(queued_node)
            if queued_children is not None:
                for queued_child in queued_children:
                    if not isinstance(queued_child, weakref.ProxyTypes):
                        _close_if_coroutine(queued_child)

    return _CallableInspection(
        is_async=is_async,
        has_weakref_proxy=has_weakref_proxy,
        has_opaque_descriptor=has_opaque_descriptor,
        has_cycle=has_cycle,
        limit_exceeded=limit_exceeded,
        layers=tuple(layers),
    )


def _iter_icontract_invariants(target: Any, budget: _InspectionBudget) -> tuple[list[Any], bool]:
    callables: list[Any] = []
    preserve_async = isinstance(target, type)
    invariants = _safe_getattr(target, "__invariants__", preserve_async=preserve_async)
    if preserve_async and invariants is not None and not isinstance(invariants, weakref.ProxyTypes):
        if _is_async_obj(invariants) or isinstance(
            invariants, (property, functools.cached_property, DynamicClassAttribute)
        ):
            _append_child(callables, invariants)
            return callables, False
    if isinstance(invariants, Iterable) and not isinstance(invariants, (str, bytes, bytearray)):
        for invariant in invariants:
            if not budget.consume():
                return callables, True
            cond = _safe_getattr(invariant, "condition", preserve_async=True)
            if cond is not None:
                _append_child(callables, cond)
    return callables, False


def _iter_icontract_callables(layer: Any, budget: _InspectionBudget) -> tuple[list[Any], bool]:
    callables: list[Any] = []
    preconditions = _safe_getattr(layer, "__preconditions__")
    if isinstance(preconditions, Iterable) and not isinstance(preconditions, (str, bytes, bytearray)):
        for item in preconditions:
            if not budget.consume():
                return callables, True
            cond = _safe_getattr(item, "condition", preserve_async=True)
            if cond is not None:
                _append_child(callables, cond)
            elif isinstance(item, Iterable) and not isinstance(item, (str, bytes, bytearray)):
                for contract in item:
                    if not budget.consume():
                        return callables, True
                    sub_cond = _safe_getattr(contract, "condition", preserve_async=True)
                    if sub_cond is not None:
                        _append_child(callables, sub_cond)

    postconditions = _safe_getattr(layer, "__postconditions__")
    if isinstance(postconditions, Iterable) and not isinstance(postconditions, (str, bytes, bytearray)):
        for contract in postconditions:
            if not budget.consume():
                return callables, True
            cond = _safe_getattr(contract, "condition", preserve_async=True)
            if cond is not None:
                _append_child(callables, cond)

    snapshots = _safe_getattr(layer, "__postcondition_snapshots__")
    if isinstance(snapshots, Iterable) and not isinstance(snapshots, (str, bytes, bytearray)):
        for snapshot in snapshots:
            if not budget.consume():
                return callables, True
            capture = _safe_getattr(snapshot, "capture", preserve_async=True)
            if capture is not None:
                _append_child(callables, capture)

    inv_callables, inv_limit = _iter_icontract_invariants(layer, budget)
    callables.extend(inv_callables)
    if inv_limit:
        return callables, True

    return callables, False


def _get_type_hints_safe(obj: Any) -> dict[str, Any]:
    if isinstance(obj, weakref.ProxyTypes):
        return {}
    try:
        hints = typing.get_type_hints(obj, include_extras=True)
    except Exception:
        raw = _safe_getattr(obj, "__annotations__")
        if not isinstance(raw, Mapping):
            return {}
        fn_glob: Mapping[str, Any] | None = None
        if isinstance(obj, type):
            fn_glob = _class_namespace(obj)
        else:
            raw_glob = _safe_getattr(obj, "__globals__")
            if isinstance(raw_glob, Mapping):
                fn_glob = raw_glob
        resolved: dict[str, Any] = {}
        for k, v in raw.items():
            key = str(k)
            if isinstance(v, str) and fn_glob is not None:
                stripped = v.strip()
                if stripped in fn_glob:
                    resolved[key] = fn_glob[stripped]
                    continue
            resolved[key] = v
        return resolved
    return dict(hints)


def _collect_types_from_hint(
    hint: Any,
    out_types: dict[int, type[Any]],
    seen_hints: set[int],
    budget: _InspectionBudget,
) -> bool:
    stack: list[Any] = [hint]
    while stack:
        item = stack.pop()
        if item is None or type(item) in (str, bytes, int, float, bool):
            continue
        if isinstance(item, weakref.ProxyTypes):
            continue
        item_id = id(item)
        if item_id in seen_hints:
            continue
        if not budget.consume():
            return True
        seen_hints.add(item_id)

        if isinstance(item, type):
            if not _is_stdlib_or_builtin_type(item):
                out_types[item_id] = item
            continue

        if isinstance(item, (list, tuple)):
            stack.extend(item)
            continue

        if isinstance(item, typing.TypeAliasType):
            stack.append(item.__value__)
            continue

        if isinstance(item, typing.TypeVar):
            if item.__bound__ is not None:
                stack.append(item.__bound__)
            stack.extend(item.__constraints__)
            continue

        supertype = _safe_getattr(item, "__supertype__")
        if supertype is not None:
            stack.append(supertype)

        origin = typing.get_origin(item)
        if origin is not None:
            stack.append(origin)
        args = typing.get_args(item)
        if args:
            stack.extend(args)
    return False


def _collect_function_body_types(
    fn: FunctionType,
    out_types: dict[int, type[Any]],
    budget: _InspectionBudget,
) -> bool:
    fn_glob = fn.__globals__
    for name in fn.__code__.co_names:
        val = fn_glob.get(name)
        if val is None or isinstance(val, weakref.ProxyTypes):
            continue
        cand_cls = val if isinstance(val, type) else type(val)
        if not _is_stdlib_or_builtin_type(cand_cls):
            cand_id = id(cand_cls)
            if cand_id not in out_types:
                if not budget.consume():
                    return True
                out_types[cand_id] = cand_cls
    closure = fn.__closure__
    if isinstance(closure, tuple):
        for cell in closure:
            try:
                cell_val = cell.cell_contents
            except ValueError:
                continue
            if cell_val is None or isinstance(cell_val, weakref.ProxyTypes):
                continue
            cand_cls = cell_val if isinstance(cell_val, type) else type(cell_val)
            if not _is_stdlib_or_builtin_type(cand_cls):
                cand_id = id(cand_cls)
                if cand_id not in out_types:
                    if not budget.consume():
                        return True
                    out_types[cand_id] = cand_cls
    return False


def _unwrap_class_member_layers(member: Any) -> list[Any]:
    layers: list[Any] = []
    seen: set[int] = set()
    cur: Any = member
    for _ in range(_MAX_MEMBER_UNWRAP_DEPTH):
        if cur is None or isinstance(cur, weakref.ProxyTypes) or isinstance(cur, _BUILTIN_DESCRIPTOR_TYPES):
            break
        cur_id = id(cur)
        if cur_id in seen:
            break
        seen.add(cur_id)
        layers.append(cur)
        if isinstance(cur, (staticmethod, classmethod)):
            cur = cur.__func__
        elif isinstance(cur, functools.cached_property):
            cur = cur.func
        elif isinstance(cur, property):
            cur = cur.fget
        elif isinstance(cur, DynamicClassAttribute):
            cur = cur.fget
        else:
            wrapped = _safe_getattr(cur, "__wrapped__")
            if wrapped is not None and wrapped is not cur:
                cur = wrapped
            else:
                break
    return layers


def _collect_referenced_types(
    layer: Any,
    budget: _InspectionBudget,
) -> tuple[list[type[Any]], dict[str, list[type[Any]]], bool]:
    if isinstance(layer, weakref.ProxyTypes) or _is_icontract_checkers_wrapper(layer):
        return [], {}, False

    root_types: dict[int, type[Any]] = {}
    param_types: dict[str, list[type[Any]]] = {}

    hints = _get_type_hints_safe(layer)
    for param_name, hint in hints.items():
        per_param: dict[int, type[Any]] = {}
        per_param_seen: set[int] = set()
        if _collect_types_from_hint(hint, per_param, per_param_seen, budget):
            return list(root_types.values()), param_types, True
        if per_param:
            target_key = "__return__" if param_name == "return" else param_name
            param_types[target_key] = list(per_param.values())
            root_types.update(per_param)

    if isinstance(layer, FunctionType):
        if _collect_function_body_types(layer, root_types, budget):
            return list(root_types.values()), param_types, True

    all_types: dict[int, type[Any]] = {}
    field_seen_hints: set[int] = set()
    queue: list[type[Any]] = list(root_types.values())
    while queue:
        cls = queue.pop()
        if isinstance(cls, weakref.ProxyTypes) or _is_stdlib_or_builtin_type(cls):
            continue
        mro = _safe_getattr(cls, "__mro__", (cls,))
        if not isinstance(mro, tuple):
            mro = (cls,)
        for mro_cls in mro:
            if mro_cls is object or not isinstance(mro_cls, type) or _is_stdlib_or_builtin_type(mro_cls):
                continue
            mro_id = id(mro_cls)
            if mro_id in all_types:
                continue
            if not budget.consume():
                return list(all_types.values()), param_types, True
            all_types[mro_id] = mro_cls

            for field_hint in _get_type_hints_safe(mro_cls).values():
                nested_types: dict[int, type[Any]] = {}
                if _collect_types_from_hint(field_hint, nested_types, field_seen_hints, budget):
                    return list(all_types.values()), param_types, True
                for nested_id, nested_cls in nested_types.items():
                    if nested_id not in all_types:
                        queue.append(nested_cls)

            for ctor_name in ("__init__", "__new__"):
                ctor_member = inspect.getattr_static(mro_cls, ctor_name, None)
                if ctor_member is None or isinstance(ctor_member, _BUILTIN_DESCRIPTOR_TYPES):
                    continue
                for ctor_layer in _unwrap_class_member_layers(ctor_member):
                    if not isinstance(ctor_layer, FunctionType) or _is_icontract_checkers_wrapper(ctor_layer):
                        continue
                    for ctor_hint in _get_type_hints_safe(ctor_layer).values():
                        ctor_nested: dict[int, type[Any]] = {}
                        ctor_seen: set[int] = set()
                        if _collect_types_from_hint(ctor_hint, ctor_nested, ctor_seen, budget):
                            return list(all_types.values()), param_types, True
                        for nested_id, nested_cls in ctor_nested.items():
                            if nested_id not in all_types:
                                queue.append(nested_cls)
                    body_nested: dict[int, type[Any]] = {}
                    if _collect_function_body_types(ctor_layer, body_nested, budget):
                        return list(all_types.values()), param_types, True
                    for nested_id, nested_cls in body_nested.items():
                        if nested_id not in all_types:
                            queue.append(nested_cls)

    return list(all_types.values()), param_types, False


def _function_namespace(fn: Any) -> dict[str, Any]:
    namespace: dict[str, Any] = {}
    # Exact Python LEGB order: populate module globals first, then overlay closure freevars.
    fn_glob = _safe_getattr(fn, "__globals__")
    if isinstance(fn_glob, Mapping):
        namespace.update(fn_glob)
    closure = _safe_getattr(fn, "__closure__")
    code = _safe_getattr(fn, "__code__")
    if isinstance(closure, tuple) and code is not None:
        freevars = _safe_getattr(code, "co_freevars")
        if isinstance(freevars, tuple):
            for var_name, cell in zip(freevars, closure, strict=False):
                try:
                    namespace[var_name] = cell.cell_contents
                except ValueError:
                    continue
    return namespace


def _class_namespace(cls: type[Any]) -> dict[str, Any]:
    mod_name = getattr(cls, "__module__", "")
    mod = sys.modules.get(mod_name, None) if isinstance(mod_name, str) else None
    if mod is None:
        return {}
    return dict(vars(mod))


def _source_file_may_contain_sections(obj: Any, sections: tuple[str, ...]) -> bool:
    mod_name = getattr(obj, "__module__", None)
    if not isinstance(mod_name, str) or not mod_name:
        return True
    mod = sys.modules.get(mod_name)
    src_file = getattr(mod, "__file__", None) if mod is not None else None
    if not isinstance(src_file, str) or not src_file:
        return True
    file_lines = linecache.getlines(src_file)
    if not file_lines:
        return True
    return any(sec in line for line in file_lines for sec in sections)


def _extract_pep316_expressions(obj: Any, sections: tuple[str, ...]) -> list[str]:
    if isinstance(obj, weakref.ProxyTypes) or _is_icontract_checkers_wrapper(obj):
        return []
    if not _may_have_pep316_docstring(obj):
        return []

    lines: list[tuple[int, str]] | None = None
    if isinstance(obj, FunctionType):
        # CPython stores the original AST docstring in co_consts[0] even if __doc__ is mutated.
        consts = obj.__code__.co_consts
        if consts and isinstance(consts[0], str):
            raw_fn_doc = consts[0]
            if not any(sec in raw_fn_doc for sec in sections):
                return []
            lines = list(enumerate(raw_fn_doc.splitlines(), 1))
    elif isinstance(obj, type):
        if not _source_file_may_contain_sections(obj, sections):
            return []
        raw_cls_doc = inspect.getattr_static(obj, "__doc__", None)
        if isinstance(raw_cls_doc, str) and any(sec in raw_cls_doc for sec in sections):
            lines = list(enumerate(raw_cls_doc.splitlines(), 1))

    if lines is None:
        try:
            lines = list(get_doc_lines(obj))
        except Exception:
            return []
    if not lines:
        return []
    try:
        parsed = parse_sections(lines, sections, "<docstring>")
    except Exception:
        return []
    exprs: list[str] = []
    for sec in sections:
        for _, expr in parsed.sections[sec]:
            exprs.append(expr)
    return exprs


@dataclass(frozen=True, slots=True)
class _SymbolicInstance:
    cls: type[Any]


def _resolve_attribute_readonly(
    base_obj: Any,
    attr_name: str,
    *,
    is_called: bool,
    fail_on_custom_class_descriptor: bool = False,
) -> tuple[Any, bool]:
    if isinstance(base_obj, weakref.ProxyTypes):
        return base_obj, False
    if isinstance(base_obj, ModuleType):
        val = vars(base_obj).get(attr_name, _MISSING)
        if val is _MISSING:
            return None, False
        if not isinstance(val, weakref.ProxyTypes):
            _close_if_coroutine(val)
        return val, False
    if isinstance(base_obj, type):
        return _resolve_static_member(
            base_obj,
            attr_name,
            None,
            fail_on_opaque_class_descriptor=is_called,
            fail_on_custom_class_descriptor=fail_on_custom_class_descriptor,
        )

    owner = type(base_obj)
    type_member = inspect.getattr_static(owner, attr_name, _MISSING)
    # CPython PyObject_GenericGetAttr: data descriptors preempt instance.__dict__ only if they define __get__.
    is_data_descr = (
        type_member is not _MISSING
        and not isinstance(type_member, weakref.ProxyTypes)
        and inspect.getattr_static(type(type_member), "__get__", None) is not None
        and (
            inspect.getattr_static(type(type_member), "__set__", None) is not None
            or inspect.getattr_static(type(type_member), "__delete__", None) is not None
        )
    )
    if is_data_descr:
        return _resolve_static_member(owner, attr_name, base_obj)

    inst_dict: Mapping[str, Any] | None = None
    try:
        raw_dict = object.__getattribute__(base_obj, "__dict__")
        if isinstance(raw_dict, Mapping):
            inst_dict = raw_dict
    except AttributeError:
        inst_dict = None

    if inst_dict is not None and attr_name in inst_dict:
        inst_val = inst_dict[attr_name]
        if not isinstance(inst_val, weakref.ProxyTypes):
            _close_if_coroutine(inst_val)
        return inst_val, False
    if type_member is not _MISSING:
        return _resolve_static_member(owner, attr_name, base_obj)
    return None, False


def _extract_subscript_key(slice_node: ast.AST) -> tuple[bool, Any]:
    if isinstance(slice_node, ast.Constant):
        return True, slice_node.value
    if (
        isinstance(slice_node, ast.UnaryOp)
        and isinstance(slice_node.op, (ast.USub, ast.UAdd))
        and isinstance(slice_node.operand, ast.Constant)
        and isinstance(slice_node.operand.value, int)
        and not isinstance(slice_node.operand.value, bool)
    ):
        val = slice_node.operand.value
        return True, (-val if isinstance(slice_node.op, ast.USub) else +val)
    return False, None


def _resolve_field_hint_types(
    owner: type[Any],
    attr_name: str,
    budget: _InspectionBudget,
) -> tuple[list[type[Any]], bool]:
    found: dict[int, type[Any]] = {}
    mro = _safe_getattr(owner, "__mro__", (owner,))
    if not isinstance(mro, tuple):
        mro = (owner,)
    for mro_cls in mro:
        if mro_cls is object or not isinstance(mro_cls, type) or _is_stdlib_or_builtin_type(mro_cls):
            continue
        hints = _get_type_hints_safe(mro_cls)
        if attr_name in hints:
            seen: set[int] = set()
            if _collect_types_from_hint(hints[attr_name], found, seen, budget):
                return list(found.values()), True
    return list(found.values()), False


def _resolve_member_on_base(
    base_obj: Any,
    attr_name: str,
    *,
    is_called: bool,
    budget: _InspectionBudget,
) -> tuple[list[Any], bool, bool]:
    results: list[Any] = []
    opaque_found = False
    if isinstance(base_obj, _SymbolicInstance):
        ann_cls = base_obj.cls
        resolved, opaque = _resolve_static_member(
            ann_cls,
            attr_name,
            None,
            fail_on_opaque_class_descriptor=is_called,
            fail_on_custom_class_descriptor=True,
        )
        if opaque:
            opaque_found = True
        if resolved is not None:
            _append_child(results, resolved)
            if not is_called:
                getter: Any = None
                if isinstance(resolved, property):
                    getter = resolved.fget
                elif isinstance(resolved, functools.cached_property):
                    getter = resolved.func
                elif isinstance(resolved, DynamicClassAttribute):
                    getter = resolved.fget
                if getter is not None and not isinstance(getter, weakref.ProxyTypes):
                    ret_hint = _get_type_hints_safe(getter).get("return")
                    if ret_hint is not None:
                        ret_types: dict[int, type[Any]] = {}
                        ret_seen: set[int] = set()
                        if _collect_types_from_hint(ret_hint, ret_types, ret_seen, budget):
                            return results, opaque_found, True
                        for ret_cls in ret_types.values():
                            results.append(_SymbolicInstance(ret_cls))
        field_types, limit_hit = _resolve_field_hint_types(ann_cls, attr_name, budget)
        for field_cls in field_types:
            results.append(_SymbolicInstance(field_cls))
        return results, opaque_found, limit_hit

    resolved, attr_opaque = _resolve_attribute_readonly(
        base_obj,
        attr_name,
        is_called=is_called,
        fail_on_custom_class_descriptor=True,
    )
    if attr_opaque:
        opaque_found = True
    if resolved is not None:
        _append_child(results, resolved)
    return results, opaque_found, False


def _resolve_ast_expr(
    node: ast.AST,
    namespace: Mapping[str, Any],
    param_types: Mapping[str, list[type[Any]]],
    *,
    is_called: bool,
    budget: _InspectionBudget,
    depth: int = 0,
) -> tuple[list[Any], bool, bool]:
    if depth > _MAX_UNWRAP_DEPTH or not budget.consume():
        return [], False, True

    if isinstance(node, ast.Name):
        # Local parameters, ``__return__``, and ``self`` always shadow module globals.
        if node.id in param_types:
            return [_SymbolicInstance(cls) for cls in param_types[node.id]], False, False
        if node.id in namespace:
            val = namespace[node.id]
            if not isinstance(val, weakref.ProxyTypes):
                _close_if_coroutine(val)
            return [val], False, False
        return [], False, False

    if isinstance(node, ast.Attribute):
        if isinstance(node.value, ast.Name) and node.value.id in ("__old__", "old") and node.attr in param_types:
            return [_SymbolicInstance(cls) for cls in param_types[node.attr]], False, False

        bases, base_opaque, base_limit = _resolve_ast_expr(
            node.value,
            namespace,
            param_types,
            is_called=False,
            budget=budget,
            depth=depth + 1,
        )
        results: list[Any] = []
        opaque_found = base_opaque
        if base_limit:
            return results, opaque_found, True
        for base_obj in bases:
            members, member_opaque, member_limit = _resolve_member_on_base(
                base_obj,
                node.attr,
                is_called=is_called,
                budget=budget,
            )
            opaque_found = opaque_found or member_opaque
            results.extend(members)
            if member_limit:
                return results, opaque_found, True
        return results, opaque_found, False

    if isinstance(node, ast.Subscript):
        has_key, key = _extract_subscript_key(node.slice)
        if not has_key:
            return [], False, False
        bases, base_opaque, base_limit = _resolve_ast_expr(
            node.value,
            namespace,
            param_types,
            is_called=False,
            budget=budget,
            depth=depth + 1,
        )
        if base_limit:
            return [], base_opaque, True
        results = []
        for base_obj in bases:
            if isinstance(base_obj, weakref.ProxyTypes):
                results.append(base_obj)
            elif type(base_obj) in (dict, MappingProxyType, collections.OrderedDict) and key in base_obj:
                _append_child(results, base_obj[key])
            elif (
                type(base_obj) in (list, tuple)
                and isinstance(key, int)
                and not isinstance(key, bool)
                and -len(base_obj) <= key < len(base_obj)
            ):
                _append_child(results, base_obj[key])
        return results, base_opaque, False

    if isinstance(node, ast.Call):
        if (
            isinstance(node.func, ast.Name)
            and node.func.id == "getattr"
            and len(node.args) >= 2
            and isinstance(node.args[1], ast.Constant)
            and isinstance(node.args[1].value, str)
        ):
            attr_name = node.args[1].value
            bases, base_opaque, base_limit = _resolve_ast_expr(
                node.args[0],
                namespace,
                param_types,
                is_called=False,
                budget=budget,
                depth=depth + 1,
            )
            if base_limit:
                return [], base_opaque, True
            results = []
            opaque_found = base_opaque
            for base_obj in bases:
                members, member_opaque, member_limit = _resolve_member_on_base(
                    base_obj,
                    attr_name,
                    is_called=is_called,
                    budget=budget,
                )
                opaque_found = opaque_found or member_opaque
                results.extend(members)
                if member_limit:
                    return results, opaque_found, True
            return results, opaque_found, False

        if isinstance(node.func, ast.Name) and node.func.id == "globals" and not node.args and not node.keywords:
            return [dict(namespace)], False, False

        callees, callee_opaque, callee_limit = _resolve_ast_expr(
            node.func,
            namespace,
            param_types,
            is_called=False,
            budget=budget,
            depth=depth + 1,
        )
        if callee_limit:
            return [], callee_opaque, True
        results = []
        for callee in callees:
            if isinstance(callee, type) and not _is_stdlib_or_builtin_type(callee):
                results.append(_SymbolicInstance(callee))
            elif isinstance(callee, (FunctionType, MethodType)):
                ret_hint = _get_type_hints_safe(callee).get("return")
                if ret_hint is not None:
                    ret_types: dict[int, type[Any]] = {}
                    ret_seen: set[int] = set()
                    if _collect_types_from_hint(ret_hint, ret_types, ret_seen, budget):
                        return results, callee_opaque, True
                    for ret_cls in ret_types.values():
                        results.append(_SymbolicInstance(ret_cls))
        return results, callee_opaque, False

    return [], False, False


def _extract_pep316_objects(
    obj: Any,
    sections: tuple[str, ...],
    namespace: Mapping[str, Any],
    param_types: Mapping[str, list[type[Any]]],
    budget: _InspectionBudget,
) -> tuple[list[Any], bool, bool]:
    exprs = _extract_pep316_expressions(obj, sections)
    if not exprs:
        return [], False, False

    objects: list[Any] = []
    has_opaque = False
    checked_dunder_owners: set[int] = set()
    for expr in exprs:
        if not budget.consume():
            return objects, has_opaque, True
        try:
            tree = ast.parse(expr.strip(), mode="eval")
        except SyntaxError:
            continue
        called_nodes = {id(n.func) for n in ast.walk(tree) if isinstance(n, ast.Call)}
        for ast_node in ast.walk(tree):
            if not isinstance(ast_node, (ast.Name, ast.Attribute, ast.Subscript, ast.Call)):
                continue
            resolved_objs, node_opaque, node_limit = _resolve_ast_expr(
                ast_node,
                namespace,
                param_types,
                is_called=id(ast_node) in called_nodes,
                budget=budget,
            )
            if node_opaque:
                has_opaque = True
            for resolved_obj in resolved_objs:
                if isinstance(resolved_obj, _SymbolicInstance):
                    continue
                if isinstance(resolved_obj, weakref.ProxyTypes):
                    objects.append(resolved_obj)
                    continue
                if resolved_obj is None or type(resolved_obj) in (
                    int,
                    float,
                    bool,
                    str,
                    bytes,
                    bytearray,
                    ModuleType,
                ):
                    continue
                _append_child(objects, resolved_obj)
                if not isinstance(resolved_obj, type):
                    owner_cls = type(resolved_obj)
                    owner_id = id(owner_cls)
                    if owner_id not in checked_dunder_owners and not _is_stdlib_or_builtin_type(owner_cls):
                        checked_dunder_owners.add(owner_id)
                        for dunder in _SYNC_MAGIC_DUNDERS:
                            d_res, d_opaque = _resolve_static_member(
                                owner_cls,
                                dunder,
                                None,
                                fail_on_opaque_class_descriptor=True,
                            )
                            if d_opaque:
                                has_opaque = True
                            if d_res is not None:
                                _append_child(objects, d_res)
            if node_limit:
                return objects, has_opaque, True
    return objects, has_opaque, False


def _is_async_callable(fn: Callable[..., Any]) -> bool:
    return _inspect_callable(fn).is_async


def _unsupported_callable_reason(fn: Callable[..., Any]) -> str | None:
    budget = _InspectionBudget(_MAX_UNWRAP_NODES)
    class_scan_budget = _InspectionBudget(_MAX_CLASS_SCAN_MEMBERS)
    root_inspection = _inspect_callable(fn, budget)
    root_reason = _inspection_reason(root_inspection, is_axiom=True)
    if root_reason is not None:
        return root_reason

    checked_layers: dict[int, Any] = {}
    checked_types: dict[int, type[Any]] = {}
    seen_contracts: dict[int, Any] = {}
    pending_layers: list[Any] = list(root_inspection.layers)

    def _inspect_contract_objects(contract_objs: Iterable[Any]) -> str | None:
        for contract_fn in contract_objs:
            if isinstance(contract_fn, weakref.ProxyTypes):
                return _WEAKREF_PROXY_REASON
            contract_id = id(contract_fn)
            if contract_id in seen_contracts:
                continue
            if len(seen_contracts) >= _MAX_UNWRAP_NODES or not budget.consume():
                return _INSPECTION_LIMIT_REASON
            seen_contracts[contract_id] = contract_fn
            c_inspection = _inspect_callable(contract_fn, budget)
            c_reason = _inspection_reason(c_inspection, is_axiom=False)
            if c_reason is not None:
                return c_reason
            pending_layers.extend(c_inspection.layers)
        return None

    while pending_layers:
        layer = pending_layers.pop()
        if isinstance(layer, weakref.ProxyTypes):
            return _WEAKREF_PROXY_REASON
        layer_id = id(layer)
        if layer_id in checked_layers:
            continue
        if len(checked_layers) >= _MAX_UNWRAP_NODES or not budget.consume():
            return _INSPECTION_LIMIT_REASON
        checked_layers[layer_id] = layer

        contract_callables, iter_limit_exceeded = _iter_icontract_callables(layer, budget)
        if iter_limit_exceeded:
            return _INSPECTION_LIMIT_REASON
        reason = _inspect_contract_objects(contract_callables)
        if reason is not None:
            return reason

        ref_types, param_types, types_limit_exceeded = _collect_referenced_types(layer, budget)
        if types_limit_exceeded:
            return _INSPECTION_LIMIT_REASON

        if isinstance(layer, FunctionType):
            pep316_objs, pep316_opaque, pep316_limit = _extract_pep316_objects(
                layer,
                ("pre", "post"),
                _function_namespace(layer),
                param_types,
                budget,
            )
            reason = _inspect_contract_objects(pep316_objs)
            if reason is not None:
                return reason
            if pep316_opaque:
                return _OPAQUE_DESCRIPTOR_REASON
            if pep316_limit:
                return _INSPECTION_LIMIT_REASON
            if not _is_icontract_checkers_wrapper(layer):
                layer_co_names = layer.__code__.co_names
                for ref_cls in ref_types:
                    if _is_stdlib_or_builtin_type(ref_cls):
                        continue
                    for attr_name in layer_co_names:
                        prop_member = inspect.getattr_static(ref_cls, attr_name, None)
                        if prop_member is None or isinstance(prop_member, _BUILTIN_DESCRIPTOR_TYPES):
                            continue
                        if isinstance(prop_member, (property, functools.cached_property, DynamicClassAttribute)):
                            getter = (
                                prop_member.func
                                if isinstance(prop_member, functools.cached_property)
                                else prop_member.fget
                            )
                            if (
                                getter is not None
                                and not isinstance(getter, weakref.ProxyTypes)
                                and _is_async_obj(getter)
                            ):
                                _close_if_coroutine(getter)
                                return _ASYNC_CONTRACT_REASON
                        elif not isinstance(prop_member, weakref.ProxyTypes):
                            p_get = inspect.getattr_static(type(prop_member), "__get__", None)
                            if p_get is not None and not isinstance(p_get, weakref.ProxyTypes) and _is_async_obj(p_get):
                                _close_if_coroutine(p_get)
                                return _ASYNC_CONTRACT_REASON

        for ref_cls in ref_types:
            if _is_stdlib_or_builtin_type(ref_cls):
                continue
            cls_id = id(ref_cls)
            if cls_id in checked_types:
                continue
            if len(checked_types) >= _MAX_UNWRAP_NODES or not class_scan_budget.consume():
                return _INSPECTION_LIMIT_REASON
            checked_types[cls_id] = ref_cls

            inv_callables, inv_limit = _iter_icontract_invariants(ref_cls, budget)
            if inv_limit:
                return _INSPECTION_LIMIT_REASON
            reason = _inspect_contract_objects(inv_callables)
            if reason is not None:
                return reason

            magic_objs: list[Any] = []
            for dunder in _SYNC_MAGIC_DUNDERS:
                d_res, d_opaque = _resolve_static_member(
                    ref_cls,
                    dunder,
                    None,
                    fail_on_opaque_class_descriptor=True,
                )
                if d_opaque:
                    return _OPAQUE_DESCRIPTOR_REASON
                if d_res is not None:
                    _append_child(magic_objs, d_res)
            reason = _inspect_contract_objects(magic_objs)
            if reason is not None:
                return reason

            for member in ref_cls.__dict__.values():
                if not class_scan_budget.consume():
                    return _INSPECTION_LIMIT_REASON
                if isinstance(member, weakref.ProxyTypes) or isinstance(member, _BUILTIN_DESCRIPTOR_TYPES):
                    continue
                for target_member in _unwrap_class_member_layers(member):
                    if (
                        inspect.getattr_static(target_member, "__preconditions__", None) is not None
                        or inspect.getattr_static(target_member, "__postconditions__", None) is not None
                        or inspect.getattr_static(target_member, "__postcondition_snapshots__", None) is not None
                        or inspect.getattr_static(target_member, "__invariants__", None) is not None
                    ):
                        method_contracts, method_limit = _iter_icontract_callables(target_member, budget)
                        if method_limit:
                            return _INSPECTION_LIMIT_REASON
                        reason = _inspect_contract_objects(method_contracts)
                        if reason is not None:
                            return reason
                    if (
                        isinstance(target_member, FunctionType)
                        and not _is_icontract_checkers_wrapper(target_member)
                        and _may_have_pep316_docstring(target_member)
                    ):
                        method_param_types: dict[str, list[type[Any]]] = {"self": [ref_cls], "cls": [ref_cls]}
                        for m_param, m_hint in _get_type_hints_safe(target_member).items():
                            m_types: dict[int, type[Any]] = {}
                            m_seen: set[int] = set()
                            if _collect_types_from_hint(m_hint, m_types, m_seen, budget):
                                return _INSPECTION_LIMIT_REASON
                            if m_types:
                                m_key = "__return__" if m_param == "return" else m_param
                                method_param_types[m_key] = list(m_types.values())
                        m_pep_objs, m_pep_opaque, m_pep_limit = _extract_pep316_objects(
                            target_member,
                            ("pre", "post"),
                            _function_namespace(target_member),
                            method_param_types,
                            budget,
                        )
                        reason = _inspect_contract_objects(m_pep_objs)
                        if reason is not None:
                            return reason
                        if m_pep_opaque:
                            return _OPAQUE_DESCRIPTOR_REASON
                        if m_pep_limit:
                            return _INSPECTION_LIMIT_REASON

            mro = _safe_getattr(ref_cls, "__mro__", (ref_cls,))
            if not isinstance(mro, tuple):
                mro = (ref_cls,)
            for mro_cls in mro:
                if mro_cls is object or not isinstance(mro_cls, type) or _is_stdlib_or_builtin_type(mro_cls):
                    continue
                cls_pep316_objs, cls_pep316_opaque, cls_pep316_limit = _extract_pep316_objects(
                    mro_cls,
                    ("inv",),
                    _class_namespace(mro_cls),
                    {"self": [ref_cls]},
                    budget,
                )
                reason = _inspect_contract_objects(cls_pep316_objs)
                if reason is not None:
                    return reason
                if cls_pep316_opaque:
                    return _OPAQUE_DESCRIPTOR_REASON
                if cls_pep316_limit:
                    return _INSPECTION_LIMIT_REASON

    return None


def _discover_python_files(target: Path) -> list[Path]:
    if not target.exists():
        raise FileNotFoundError(f"Target path does not exist: {target}")
    if target.is_file():
        if target.suffix != ".py":
            raise ValueError(f"Expected a .py file, got: {target}")
        return [target]
    if target.is_dir():
        files = [p for p in sorted(target.rglob("*.py")) if p.name != "__init__.py" and not p.name.startswith("_")]
        return files
    raise ValueError(f"Unsupported target path: {target}")


def _load_module(path: Path) -> ModuleType:
    resolved = path.resolve()
    digest = hashlib.sha256(str(resolved).encode("utf-8")).hexdigest()[:12]
    module_name = f"_first_ade_target_{resolved.stem}_{digest}"
    spec = importlib.util.spec_from_file_location(module_name, resolved)
    if spec is None or spec.loader is None:
        raise ImportError(f"Unable to create module spec for {resolved}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    try:
        spec.loader.exec_module(module)
    except Exception:
        sys.modules.pop(module_name, None)
        raise
    return module


def _collect_axiom_functions(module: ModuleType) -> list[Callable[..., Any]]:
    funcs: list[Callable[..., Any]] = []
    for name, obj in sorted(vars(module).items()):
        if name.startswith("_") or isinstance(obj, weakref.ProxyTypes):
            continue
        try:
            is_fn = inspect.isfunction(obj)
        except ReferenceError:
            continue
        if is_fn and getattr(obj, "__module__", None) == module.__name__:
            funcs.append(obj)
    return sorted(funcs, key=lambda fn: fn.__code__.co_firstlineno)


def _classify_messages(
    messages: list[AnalysisMessage],
    skipped_reasons: list[str],
) -> tuple[VerdictStatus, str, str | None]:
    if any(m.state in _REFUTED_STATES for m in messages):
        first = next(m for m in messages if m.state in _REFUTED_STATES)
        return VerdictStatus.REFUTED, first.message, first.message
    if any(m.state == MessageType.PRE_UNSAT for m in messages):
        first = next(m for m in messages if m.state == MessageType.PRE_UNSAT)
        return VerdictStatus.VACUOUS, first.message, None
    if skipped_reasons:
        return VerdictStatus.UNKNOWN, f"Skipped unverified axiom: {'; '.join(skipped_reasons)}", None
    if any(m.state in _UNKNOWN_STATES for m in messages):
        first = next(m for m in messages if m.state in _UNKNOWN_STATES)
        return VerdictStatus.UNKNOWN, first.message, None
    if messages and all(m.state == MessageType.CONFIRMED for m in messages):
        return VerdictStatus.PROVED, messages[0].message, None
    return VerdictStatus.UNKNOWN, "Solver produced no confirmation verdict.", None


class _AsyncExecutionDetected(BaseException):
    """Private signal raised by sys.monitoring before an async or unsupported callable executes."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def _runtime_target_is_async(obj: Any, depth: int = 0) -> str | None:
    if depth > 16:
        return None
    obj_type = type(obj)
    if obj_type is FunctionType:
        return _ASYNC_CONTRACT_REASON if (obj.__code__.co_flags & _CO_ASYNC_MASK) else None
    if obj_type in _FAST_C_CALLABLE_TYPES:
        return None
    if obj_type is MethodType:
        return _runtime_target_is_async(obj.__func__, depth + 1)
    if isinstance(obj, weakref.ProxyTypes):
        return _WEAKREF_PROXY_REASON
    if obj_type is CoroutineType:
        obj.close()
        return _ASYNC_CONTRACT_REASON
    if obj_type is AsyncGeneratorType:
        return _ASYNC_CONTRACT_REASON
    if isinstance(obj, (staticmethod, classmethod)):
        return _runtime_target_is_async(obj.__func__, depth + 1)
    if isinstance(obj, property):
        return _runtime_target_is_async(obj.fget, depth + 1) if obj.fget is not None else None
    if isinstance(obj, functools.cached_property):
        return _runtime_target_is_async(obj.func, depth + 1)
    if isinstance(obj, DynamicClassAttribute):
        return _runtime_target_is_async(obj.fget, depth + 1) if obj.fget is not None else None
    if isinstance(obj, (functools.partial, functools.partialmethod)):
        if obj_type is not functools.partial and obj_type is not functools.partialmethod:
            call_attr = inspect.getattr_static(obj_type, "__call__", None)
            if call_attr is not None and not isinstance(call_attr, _FAST_C_CALLABLE_TYPES):
                sub = _runtime_target_is_async(call_attr, depth + 1)
                if sub is not None:
                    return sub
        return _runtime_target_is_async(obj.func, depth + 1)
    if isinstance(obj, type):
        if not _is_stdlib_or_builtin_type(obj):
            if obj_type is not type:
                meta_call = inspect.getattr_static(obj_type, "__call__", None)
                if (
                    meta_call is not None
                    and meta_call is not type.__call__
                    and not isinstance(meta_call, _FAST_C_CALLABLE_TYPES)
                ):
                    sub = _runtime_target_is_async(meta_call, depth + 1)
                    if sub is not None:
                        return sub
            for dunder in _CLASS_RUNTIME_DUNDERS:
                member = inspect.getattr_static(obj, dunder, None)
                if member is not None and not isinstance(member, _FAST_C_CALLABLE_TYPES):
                    sub = _runtime_target_is_async(member, depth + 1)
                    if sub is not None:
                        return sub
        return None
    call_attr = inspect.getattr_static(obj_type, "__call__", None)
    if call_attr is not None and not isinstance(call_attr, _FAST_C_CALLABLE_TYPES):
        return _runtime_target_is_async(call_attr, depth + 1)
    return None


def _runtime_has_dynamic_call(obj: Any) -> bool:
    cur: Any = obj
    for _ in range(16):
        cur_type = type(cur)
        if cur_type is FunctionType or cur_type is MethodType or cur_type in _FAST_C_CALLABLE_TYPES:
            return False
        if isinstance(cur, functools.partial):
            if cur_type is not functools.partial:
                sub_call = inspect.getattr_static(cur_type, "__call__", None)
                if (
                    sub_call is not None
                    and type(sub_call) is not FunctionType
                    and not isinstance(sub_call, _FAST_C_CALLABLE_TYPES)
                    and inspect.getattr_static(type(sub_call), "__get__", None) is not None
                ):
                    return True
            cur = cur.func
            continue
        if isinstance(cur, type):
            if not _is_stdlib_or_builtin_type(cur):
                for ctor_dunder in ("__new__", "__init__"):
                    ctor_member = inspect.getattr_static(cur, ctor_dunder, None)
                    if (
                        ctor_member is not None
                        and type(ctor_member) is not FunctionType
                        and not isinstance(ctor_member, _FAST_C_CALLABLE_TYPES)
                    ):
                        ctor_get = inspect.getattr_static(type(ctor_member), "__get__", None)
                        if ctor_get is not None and ctor_get not in _STANDARD_BINDING_GETTERS:
                            return True
            if cur_type is type:
                return False
            meta_call = inspect.getattr_static(cur_type, "__call__", None)
            return (
                meta_call is not None
                and meta_call is not type.__call__
                and type(meta_call) is not FunctionType
                and not isinstance(meta_call, _FAST_C_CALLABLE_TYPES)
                and inspect.getattr_static(type(meta_call), "__get__", None) is not None
            )
        call_attr = inspect.getattr_static(cur_type, "__call__", None)
        return (
            call_attr is not None
            and type(call_attr) is not FunctionType
            and not isinstance(call_attr, _FAST_C_CALLABLE_TYPES)
            and inspect.getattr_static(type(call_attr), "__get__", None) is not None
        )
    return False


class _RuntimeAsyncGuard:
    """Python 3.12 PEP 669 sys.monitoring guard blocking async execution before coroutine allocation."""

    __slots__ = ("_tid", "detected_reason")

    def __init__(self) -> None:
        self._tid: int | None = None
        self.detected_reason: str | None = None

    def __enter__(self) -> _RuntimeAsyncGuard:
        monitoring = sys.monitoring
        ev = monitoring.events
        missing_arg = monitoring.MISSING
        base_mask = ev.CALL | ev.PY_RETURN
        dynamic_mask = base_mask | ev.C_RETURN | ev.C_RAISE

        tid: int | None = None
        for candidate in _MONITOR_TOOL_IDS:
            if monitoring.get_tool(candidate) is None:
                try:
                    monitoring.use_tool_id(candidate, "first_ade_async_guard")
                except ValueError:
                    continue
                tid = candidate
                break
        if tid is None:
            self.detected_reason = _MONITOR_UNAVAILABLE_REASON
            raise _AsyncExecutionDetected(_MONITOR_UNAVAILABLE_REASON)
        self._tid = tid

        checked_call_types: set[type[Any]] = set()
        checked_dunder_types: set[type[Any]] = set()
        dynamic_call_stack: list[int] = []

        def _trip(reason: str) -> None:
            if self.detected_reason is None:
                self.detected_reason = reason
            raise _AsyncExecutionDetected(reason)

        def _check_dunders(arg_type: type[Any]) -> None:
            if not _is_stdlib_or_builtin_type(arg_type):
                for dunder in ("__bool__", "__len__"):
                    member = inspect.getattr_static(arg_type, dunder, None)
                    if member is not None and not isinstance(member, _FAST_C_CALLABLE_TYPES):
                        reason = _runtime_target_is_async(member)
                        if reason is not None:
                            _trip(reason)

        def _on_call(_code: Any, _offset: int, callable_obj: Any, arg0: Any) -> None:
            obj_type = type(callable_obj)
            if obj_type is FunctionType:
                if callable_obj.__code__.co_flags & _CO_ASYNC_MASK:
                    _trip(_ASYNC_CONTRACT_REASON)
                return
            if obj_type in _FAST_NON_BUILTIN_C_TYPES:
                return
            if obj_type is BuiltinFunctionType:
                if callable_obj is len and arg0 is not missing_arg:
                    arg_type = type(arg0)
                    if arg_type not in checked_dunder_types:
                        _check_dunders(arg_type)
                        checked_dunder_types.add(arg_type)
                return
            if obj_type is MethodType:
                inner = callable_obj.__func__
                if type(inner) is FunctionType:
                    if inner.__code__.co_flags & _CO_ASYNC_MASK:
                        _trip(_ASYNC_CONTRACT_REASON)
                    return
                reason = _runtime_target_is_async(inner)
                if reason is not None:
                    _trip(reason)
                return
            if isinstance(callable_obj, weakref.ProxyTypes):
                _trip(_WEAKREF_PROXY_REASON)
            if callable_obj is bool:
                if arg0 is not missing_arg:
                    arg_type = type(arg0)
                    if arg_type is CoroutineType:
                        arg0.close()
                        _trip(_ASYNC_CONTRACT_REASON)
                    if arg_type is AsyncGeneratorType:
                        _trip(_ASYNC_CONTRACT_REASON)
                    if arg_type not in checked_dunder_types:
                        _check_dunders(arg_type)
                        checked_dunder_types.add(arg_type)
                return
            if isinstance(callable_obj, type):
                if callable_obj not in checked_call_types:
                    reason = _runtime_target_is_async(callable_obj)
                    if reason is not None:
                        _trip(reason)
                    checked_call_types.add(callable_obj)
                if _runtime_has_dynamic_call(callable_obj):
                    if not dynamic_call_stack:
                        monitoring.set_events(tid, dynamic_mask)
                    dynamic_call_stack.append(id(callable_obj))
                return
            reason = _runtime_target_is_async(callable_obj)
            if reason is not None:
                _trip(reason)
            if _runtime_has_dynamic_call(callable_obj):
                if not dynamic_call_stack:
                    monitoring.set_events(tid, dynamic_mask)
                dynamic_call_stack.append(id(callable_obj))

        def _on_c_exit(_code: Any, _offset: int, callable_obj: Any, _arg0: Any) -> None:
            if dynamic_call_stack and dynamic_call_stack[-1] == id(callable_obj):
                dynamic_call_stack.pop()
                if not dynamic_call_stack:
                    monitoring.set_events(tid, base_mask)

        def _on_py_return(_code: Any, _offset: int, retval: Any) -> None:
            ret_type = type(retval)
            if ret_type is CoroutineType:
                retval.close()
                _trip(_ASYNC_CONTRACT_REASON)
            if ret_type is AsyncGeneratorType:
                _trip(_ASYNC_CONTRACT_REASON)
            if dynamic_call_stack:
                if ret_type is FunctionType:
                    if retval.__code__.co_flags & _CO_ASYNC_MASK:
                        _trip(_ASYNC_CONTRACT_REASON)
                else:
                    reason = _runtime_target_is_async(retval)
                    if reason is not None:
                        _trip(reason)

        try:
            monitoring.register_callback(tid, ev.CALL, _on_call)
            monitoring.register_callback(tid, ev.PY_RETURN, _on_py_return)
            monitoring.register_callback(tid, ev.C_RETURN, _on_c_exit)
            monitoring.register_callback(tid, ev.C_RAISE, _on_c_exit)
            monitoring.set_events(tid, base_mask)
        except BaseException:
            self._cleanup()
            raise
        return self

    def _cleanup(self) -> None:
        tid = self._tid
        if tid is None:
            return
        self._tid = None
        monitoring = sys.monitoring
        ev = monitoring.events
        try:
            monitoring.set_events(tid, 0)
            for event_id in (ev.CALL, ev.PY_RETURN, ev.C_RETURN, ev.C_RAISE):
                monitoring.register_callback(tid, event_id, None)
        finally:
            monitoring.free_tool_id(tid)

    def __exit__(
        self,
        _exc_type: type[BaseException] | None,
        _exc_val: BaseException | None,
        _exc_tb: TracebackType | None,
    ) -> None:
        self._cleanup()


class CrossHairProver:
    """Prover implementation backed by CrossHair symbolic execution and Z3."""

    name: str = "crosshair-z3"

    def __init__(
        self,
        per_condition_timeout: float = 10.0,
        per_path_timeout: float = 3.0,
    ) -> None:
        self.per_condition_timeout = _validate_timeout(per_condition_timeout)
        self.per_path_timeout = _validate_timeout(per_path_timeout)

    def verify(self, target: Path) -> list[AxiomResult]:
        files = _discover_python_files(target)
        options = AnalysisOptionSet(
            analysis_kind=[AnalysisKind.icontract, AnalysisKind.PEP316],
            per_condition_timeout=self.per_condition_timeout,
            per_path_timeout=self.per_path_timeout,
            report_all=True,
        )
        results: list[AxiomResult] = []
        for file_path in files:
            parent_str = str(file_path.resolve().parent)
            added_path = parent_str not in sys.path
            if added_path:
                sys.path.insert(0, parent_str)
            try:
                module = _load_module(file_path)
                for fn in _collect_axiom_functions(module):
                    results.append(self._verify_function(fn, options))
            finally:
                if added_path and parent_str in sys.path:
                    sys.path.remove(parent_str)
        return results

    def _verify_function(self, fn: Callable[..., Any], options: AnalysisOptionSet) -> AxiomResult:
        t0 = time.perf_counter()
        messages: list[AnalysisMessage] = []
        skipped_reasons: list[str] = []
        try:
            unsupported_reason = _unsupported_callable_reason(fn)
            if unsupported_reason is not None:
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                return AxiomResult(
                    axiom_id=fn.__name__,
                    prover=self.name,
                    status=VerdictStatus.UNKNOWN,
                    message=unsupported_reason,
                    counterexample=None,
                    elapsed_ms=elapsed_ms,
                )
            with _RuntimeAsyncGuard() as runtime_guard:
                checkables = cc.analyze_function(fn, options)
                for chk in checkables:
                    reason = chk.skip_reason()
                    if reason is not None:
                        skipped_reasons.append(reason)
                        continue
                    messages.extend(chk.analyze())
            if runtime_guard.detected_reason is not None:
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                return AxiomResult(
                    axiom_id=fn.__name__,
                    prover=self.name,
                    status=VerdictStatus.UNKNOWN,
                    message=runtime_guard.detected_reason,
                    counterexample=None,
                    elapsed_ms=elapsed_ms,
                )
        except _AsyncExecutionDetected as async_exc:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            return AxiomResult(
                axiom_id=fn.__name__,
                prover=self.name,
                status=VerdictStatus.UNKNOWN,
                message=async_exc.reason,
                counterexample=None,
                elapsed_ms=elapsed_ms,
            )
        except Exception as exc:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            return AxiomResult(
                axiom_id=fn.__name__,
                prover=self.name,
                status=VerdictStatus.UNKNOWN,
                message=f"Prover error: {exc}",
                counterexample=None,
                elapsed_ms=elapsed_ms,
            )

        status, message, counterexample = _classify_messages(messages, skipped_reasons)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return AxiomResult(
            axiom_id=fn.__name__,
            prover=self.name,
            status=status,
            message=message,
            counterexample=counterexample,
            elapsed_ms=elapsed_ms,
        )
