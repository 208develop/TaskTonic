# internals/ttStore.py
import contextlib
import re
import threading
from typing import Any, Dict, Iterator, List, Optional, Set, Tuple, Union


_NATURAL_SORT_RE = re.compile(r"(#\d+)")
_MISSING = object()
_SKIP = object()


def _extract_list_index(key: str, prefix: Optional[str]) -> int:
    """Fast C-speed string parser for list indices like '#0' or 'sensor#12'."""
    if prefix:
        target = f"{prefix}#"
        if not key.startswith(target):
            return -1
        num_part = key[len(target):]
    else:
        if not key.startswith("#"):
            return -1
        num_part = key[1:]

    if num_part.isdigit():
        return int(num_part)
    return -1


def _natural_sort_key(key: str) -> List[Any]:
    if "#" not in key:
        return [key.lower()]
    return [
        int(t[1:]) if t.startswith("#") and t[1:].isdigit() else t.lower()
        for t in _NATURAL_SORT_RE.split(key)
    ]


def _resolve_default(field: str, default: Any) -> Tuple[bool, Any]:
    """
    Determines whether a missing field should be included and with what value.
    Returns (should_include, resolved_value).
    """
    if default is _MISSING:
        return False, None
    if isinstance(default, dict):
        if field in default:
            return True, default[field]
        return False, None
    return True, default


# ==============================================================================
# 1. PickSelection (Universal Multi-Path & Heterogeneous Collection Selector)
# ==============================================================================
class PickSelection:
    """
    Universal selector created via node.pick(...) or store.pick(...).
    Supports fixed subpaths, '.' for direct value, '*' wildcards, and '**' deep trees.
    All reads and writes acquire the underlying store lock for thread safety.
    """
    _tt_thread_safe = True
    __slots__ = ("_parent_node", "_subpaths", "_aliases", "_prefix", "_is_deep_scan")

    def __init__(
        self,
        parent_node: "StoreNode",
        subpaths: Tuple[str, ...],
        aliases: Dict[str, str],
        prefix: Optional[str] = None,
    ):
        self._parent_node = parent_node
        cleaned = []
        is_deep = False
        for sp in subpaths:
            s = sp.strip("/")
            if s == "**":
                is_deep = True
                cleaned.append("**")
                continue
            if s.startswith("**/"):
                is_deep = True
                s = s[3:]
            elif "/**" in s:
                is_deep = True
            if s or sp in (".", ""):
                cleaned.append(s if s else ".")
        self._subpaths = tuple(cleaned)
        self._aliases = {k: v.strip("/") for k, v in aliases.items()}
        self._prefix = prefix
        self._is_deep_scan = is_deep

    def _is_collection_mode_unlocked(self) -> bool:
        """Must be called while holding store._lock."""
        if self._aliases or self._is_deep_scan:
            return False

        base = self._parent_node._canonical_path
        store = self._parent_node._store

        if self._prefix is not None:
            return True

        for sp in self._subpaths:
            if sp in (".", "*", "**") or sp.endswith("/*") or sp.endswith("/**"):
                continue
            direct = f"{base}/{sp}" if base else sp
            if direct in store._data:
                return False

        children = store._children.get(base, set())
        for ch in children:
            if "#" in ch:
                return True
            ch_path = f"{base}/{ch}" if base else ch
            if store._children.get(ch_path):
                return True

        return False

    def _resolve_collection_items_unlocked(self) -> List[Tuple[str, str]]:
        """Must be called while holding store._lock."""
        store = self._parent_node._store
        base = self._parent_node._canonical_path
        base_prefix = f"{base}/" if base else ""

        items_found: Dict[str, str] = {}
        direct_children = self._parent_node.children_keys(prefix=self._prefix)

        for sp in self._subpaths:
            if sp in ("*", "**"):
                for ch in direct_children:
                    ch_canon = f"{base}/{ch}" if base else ch
                    items_found[ch] = ch_canon
            elif sp.endswith("/**") or sp.endswith("/*"):
                folder = sp[:-3] if sp.endswith("/**") else sp[:-2]
                folder = folder.strip("/")
                match_prefix = f"/{folder}/" if folder else "/"
                for known in store._known_paths:
                    if base and not known.startswith(base_prefix):
                        continue
                    rel = known[len(base_prefix):] if base else known
                    if match_prefix in f"/{rel}/":
                        item_rel = rel.split("/", 1)[0]
                        if (
                            self._prefix is not None
                            and not item_rel.startswith(f"{self._prefix}#")
                        ):
                            continue
                        item_canon = f"{base}/{item_rel}" if base else item_rel
                        items_found[item_rel] = item_canon
            elif sp == ".":
                for ch in direct_children:
                    ch_canon = f"{base}/{ch}" if base else ch
                    items_found[ch] = ch_canon
            else:
                suffix = f"/{sp}"
                matched_any_deep = False
                for known in store._known_paths:
                    if base and not known.startswith(base_prefix):
                        continue
                    if known.endswith(suffix):
                        rel_full = known[len(base_prefix):] if base else known
                        item_rel = rel_full[: -len(suffix)]
                        if not item_rel:
                            continue
                        if self._prefix is not None:
                            first_seg = item_rel.split("/", 1)[0]
                            if not first_seg.startswith(f"{self._prefix}#"):
                                continue
                        item_canon = f"{base}/{item_rel}" if base else item_rel
                        items_found[item_rel] = item_canon
                        matched_any_deep = True

                if not matched_any_deep:
                    for ch in direct_children:
                        ch_canon = f"{base}/{ch}" if base else ch
                        items_found[ch] = ch_canon

        sorted_keys = sorted(items_found.keys(), key=_natural_sort_key)
        return [(k, items_found[k]) for k in sorted_keys]

    def _extract_item_dict_unlocked(self, item_canon: str, default: Any) -> Dict[str, Any]:
        """Must be called while holding store._lock."""
        store = self._parent_node._store
        result: Dict[str, Any] = {}

        if self._aliases:
            for alias_key, rel_path in self._aliases.items():
                target = f"{item_canon}/{rel_path}" if item_canon else rel_path
                if store._referrals:
                    target = store._resolve_alias_unlocked(target)
                if target in store._data:
                    result[alias_key] = store._data[target]
                else:
                    inc, val = _resolve_default(alias_key, default)
                    if inc:
                        result[alias_key] = val
            return result

        for sp in self._subpaths:
            if sp == "*":
                for ch_key in store._get_children_keys(item_canon):
                    target = f"{item_canon}/{ch_key}" if item_canon else ch_key
                    if target in store._data:
                        result[ch_key] = store._data[target]
            elif sp == "**":
                for k, v in store._get_subtree_unlocked(item_canon):
                    result[k if k else "."] = v
            elif sp == ".":
                target = item_canon
                if target in store._data:
                    result["."] = store._data[target]
                else:
                    inc, val = _resolve_default(".", default)
                    if inc:
                        result["."] = val
            elif sp.endswith("/*"):
                sub_folder = sp[:-2].strip("/")
                folder_canon = f"{item_canon}/{sub_folder}" if item_canon else sub_folder
                for ch_key in store._get_children_keys(folder_canon):
                    target = f"{folder_canon}/{ch_key}"
                    if target in store._data:
                        key_out = f"{sub_folder}/{ch_key}" if sub_folder else ch_key
                        result[key_out] = store._data[target]
            elif sp.endswith("/**"):
                sub_folder = sp[:-3].strip("/")
                prefix = f"{item_canon}/" if item_canon else ""
                segment_match = f"/{sub_folder}/" if sub_folder else "/"
                for known in store._known_paths:
                    if prefix and not known.startswith(prefix):
                        continue
                    rel = known[len(prefix):] if prefix else known
                    if (
                        (not sub_folder or segment_match in f"/{rel}/")
                        and known in store._data
                    ):
                        result[rel] = store._data[known]
            else:
                target = f"{item_canon}/{sp}" if item_canon else sp
                if store._referrals:
                    target = store._resolve_alias_unlocked(target)
                if target in store._data:
                    result[sp] = store._data[target]
                else:
                    inc, val = _resolve_default(sp, default)
                    if inc:
                        result[sp] = val

        return result

    def get(self, default: Any = _MISSING) -> Dict[str, Any]:
        """Thread-safe snapshot retrieval for single objects or collections."""
        store = self._parent_node._store
        with store._lock:
            if not self._is_collection_mode_unlocked():
                return self._extract_item_dict_unlocked(
                    self._parent_node._canonical_path, default
                )

            output: Dict[str, Any] = {}
            for item_rel, item_canon in self._resolve_collection_items_unlocked():
                item_dict = self._extract_item_dict_unlocked(item_canon, default)
                if item_dict:
                    output[item_rel] = item_dict
            return output

    def set(self, value: Any, notify: bool = True) -> "StoreNode":
        """Writes value(s) to all picked paths, creating non-existent fields if needed."""
        self._apply_write(value, only_existing=False, notify=notify)
        return self._parent_node

    def update(self, value: Any, notify: bool = True) -> "StoreNode":
        """Writes value(s) ONLY to picked paths that already exist in the store."""
        self._apply_write(value, only_existing=True, notify=notify)
        return self._parent_node

    def _apply_write(self, value: Any, only_existing: bool, notify: bool):
        store = self._parent_node._store
        with store.group(notify=notify):
            with store._lock:
                is_col = self._is_collection_mode_unlocked()
                items = (
                    self._resolve_collection_items_unlocked()
                    if is_col
                    else [("", self._parent_node._canonical_path)]
                )
            for _, item_canon in items:
                self._write_to_item(item_canon, value, only_existing, notify)

    def _write_to_item(
        self, item_canon: str, value: Any, only_existing: bool, notify: bool
    ):
        store = self._parent_node._store
        if self._aliases:
            if isinstance(value, dict):
                for alias_key, rel_path in self._aliases.items():
                    if alias_key in value:
                        target = f"{item_canon}/{rel_path}" if item_canon else rel_path
                        store._write_canonical(target, value[alias_key], notify, only_existing)
            return

        if (
            isinstance(value, (list, tuple))
            and value
            and isinstance(value[0], (list, tuple))
            and len(value[0]) == 2
        ):
            value = dict(value)

        if isinstance(value, dict):
            if len(self._subpaths) == 1 and self._subpaths[0] not in ("*", "**", "."):
                sub_target = self._subpaths[0]
                base_target = f"{item_canon}/{sub_target}" if item_canon else sub_target
                for k, v in value.items():
                    target = f"{base_target}/{k.strip('/')}" if k != "." else base_target
                    store._write_canonical(target, v, notify, only_existing)
                return

            for k, v in value.items():
                if k == ".":
                    store._write_canonical(item_canon, v, notify, only_existing)
                    continue

                allowed = (
                    "*" in self._subpaths
                    or "**" in self._subpaths
                    or k in self._subpaths
                    or any(
                        sp.endswith("/*") and k.startswith(sp[:-1])
                        for sp in self._subpaths
                    )
                )
                if allowed:
                    target = f"{item_canon}/{k}" if item_canon else k
                    store._write_canonical(target, v, notify, only_existing)
        else:
            for sp in self._subpaths:
                if sp == ".":
                    store._write_canonical(item_canon, value, notify, only_existing)
                elif sp == "*" or sp.endswith("/*"):
                    folder = (
                        item_canon
                        if sp == "*"
                        else (f"{item_canon}/{sp[:-2]}" if item_canon else sp[:-2])
                    )
                    for ch_key in store._get_children_keys(folder):
                        target = f"{folder}/{ch_key}" if folder else ch_key
                        store._write_canonical(target, value, notify, only_existing)
                else:
                    target = f"{item_canon}/{sp}" if item_canon else sp
                    store._write_canonical(target, value, notify, only_existing)


# ==============================================================================
# 2. StoreNode (Cached Thread-Safe Structural Cursor)
# ==============================================================================
class StoreNode:
    """
    Cached structural node returned by store.at(path).
    - node['sub'] / node.get('sub') / node.set('sub', val) operate on VALUES.
    - node.at('sub') navigates the tree and returns a cached StoreNode.
    """
    _tt_thread_safe = True
    __slots__ = ("_store", "_path", "_canonical_path")

    def __init__(
        self, store: "ttStore", path: str, canonical_path: Optional[str] = None
    ):
        self._store = store
        self._path = path
        self._canonical_path = canonical_path if canonical_path is not None else path

    @property
    def path(self) -> str:
        return self._path

    @property
    def key(self) -> str:
        if not self._path:
            return ""
        return self._path.rsplit("/", 1)[-1]

    @property
    def parent(self) -> "StoreNode":
        if "/" not in self._path:
            return self._store.at("")
        parent_path, _ = self._path.rsplit("/", 1)
        return self._store.at(parent_path)

    @property
    def list_root(self) -> Optional["StoreNode"]:
        parts = self._path.split("/")
        for i in range(len(parts) - 1, -1, -1):
            part = parts[i]
            if "#" in part and part[-1].isdigit():
                return self._store.at("/".join(parts[: i + 1]))
        return None

    def get(self, subpath: str = "", default: Any = None) -> Any:
        clean = subpath.strip("/") if subpath else ""
        if not clean or clean == ".":
            with self._store._lock:
                v = self._store._data.get(self._canonical_path)
            return v if v is not None else default
        with self._store._lock:
            target = self._resolve_subpath_unlocked(clean)
            v = self._store._data.get(target)
        return v if v is not None else default

    def set(
        self,
        path_or_data: Any,
        value: Any = _MISSING,
        notify: bool = True,
    ) -> "StoreNode":
        return self._write_node(path_or_data, value, only_existing=False, notify=notify)

    def update(
        self,
        path_or_data: Any,
        value: Any = _MISSING,
        notify: bool = True,
    ) -> "StoreNode":
        return self._write_node(path_or_data, value, only_existing=True, notify=notify)

    def _write_node(
        self,
        path_or_data: Any,
        value: Any,
        only_existing: bool,
        notify: bool,
    ) -> "StoreNode":
        if value is _MISSING:
            if isinstance(path_or_data, dict):
                with self._store.group(notify=notify):
                    for k, v in path_or_data.items():
                        self._write_node(
                            str(k), v, only_existing=only_existing, notify=notify
                        )
                return self

            if isinstance(path_or_data, (list, tuple)):
                is_batch = (
                    len(path_or_data) > 0
                    and isinstance(path_or_data[0], (list, tuple))
                    and len(path_or_data[0]) == 2
                )
                if is_batch:
                    with self._store.group(notify=notify):
                        for k, v in path_or_data:
                            self._write_node(
                                str(k), v, only_existing=only_existing, notify=notify
                            )
                    return self

            self._store._write_canonical(
                self._canonical_path,
                path_or_data,
                notify=notify,
                only_existing=only_existing,
            )
            return self

        if isinstance(path_or_data, str):
            sub = path_or_data.strip("/")
            if not sub or sub == ".":
                self._store._write_canonical(
                    self._canonical_path,
                    value,
                    notify=notify,
                    only_existing=only_existing,
                )
            elif not only_existing and ("#" in sub or "." in sub):
                self._smart_set_path(sub, value, notify)
            else:
                with self._store._lock:
                    target = self._resolve_subpath_unlocked(sub)
                self._store._write_canonical(
                    target, value, notify=notify, only_existing=only_existing
                )
            return self

        raise ValueError(f"Invalid arguments for set/update: {path_or_data}")

    def __getitem__(self, subpath: str) -> Any:
        return self.get(subpath, default=None)

    def __setitem__(self, subpath: str, value: Any):
        self.set(subpath, value, notify=True)

    def __delitem__(self, subpath: str):
        self.remove(subpath)

    def at(self, subpath: str) -> "StoreNode":
        clean = subpath.strip("/")
        if not clean or clean == ".":
            return self
        full_alias = f"{self._path}/{clean}" if self._path else clean
        return self._store.at(full_alias)

    def refer(self, target_path: Union[str, "StoreNode"]) -> "StoreNode":
        target_str = (
            target_path.path
            if isinstance(target_path, StoreNode)
            else target_path.strip("/")
        )
        self._store._register_referral(self._path, target_str)
        return self

    def pick(
        self, *subpaths: str, prefix: Optional[str] = None, **aliases: str
    ) -> PickSelection:
        if not subpaths and not aliases:
            subpaths = ("*",)
        return PickSelection(self, subpaths, aliases, prefix=prefix)

    def append(self, prefix: Optional[str] = None, value: Any = _MISSING) -> "StoreNode":
        new_node = self._store._create_list_child(self, prefix)
        if value is not _MISSING:
            new_node.set(value)
        return new_node

    def extend(self, data_list: List[Any], prefix: Optional[str] = None) -> "StoreNode":
        if not isinstance(data_list, list):
            raise ValueError("extend() expects a list")
        with self._store.group():
            for item_data in data_list:
                child = self.append(prefix)
                child.set(item_data)
        return self

    def children_keys(self, prefix: Optional[str] = None) -> List[str]:
        keys = self._store._get_children_keys(self._canonical_path)
        if prefix is not None:
            target = f"{prefix}#"
            keys = [k for k in keys if k.startswith(target)]
        return keys

    def children(self, prefix: Optional[str] = None) -> Iterator["StoreNode"]:
        for k in self.children_keys(prefix=prefix):
            yield self.at(k)

    def remove(self, subpath: Optional[str] = None) -> None:
        target = self.at(subpath) if subpath else self
        self._store._remove_node(target)

    def pop(self, subpath: Optional[str] = None, default: Any = None) -> Any:
        target = self.at(subpath) if subpath else self
        return self._store._pop_node(target, default=default)

    def dict(self) -> Dict[str, Any]:
        items = self._store._get_subtree(self._path, self._canonical_path)
        return {(k if k else "."): v for k, v in items}

    def dump(self) -> List[Tuple[str, Any]]:
        return self._store._get_subtree(self._path, self._canonical_path)

    def dumps(self) -> str:
        data = self.dump()
        lines = [f"Dump of <{self._path or 'ROOT'}>:"]
        if not data:
            lines.append("  (empty)")
        else:
            for k, v in data:
                lines.append(f"  {k or '.'} = {v}")
        return "\n".join(lines)

    def group(self, source_id: Optional[str] = None, notify: bool = True):
        return self._store.group(source_id=source_id, notify=notify)

    def source(self, source_id: str):
        return self._store.source(source_id=source_id)

    def _resolve_subpath_unlocked(self, subpath: str) -> str:
        clean = subpath.strip("/")
        if self._store._referrals:
            full_alias = f"{self._path}/{clean}" if self._path else clean
            return self._store._resolve_alias_unlocked(full_alias)
        return f"{self._canonical_path}/{clean}" if self._canonical_path else clean

    def _smart_set_path(self, relative_path: str, value: Any, notify: bool):
        parts = relative_path.split("/")
        last_idx = len(parts) - 1

        with self._store._lock:
            cursor = self
            for i, part in enumerate(parts):
                if not part:
                    continue
                elif part == "#":
                    cursor = cursor.append(None)
                elif part == ".":
                    cursor = cursor._get_last_list_child_unlocked(prefix=None)
                elif part.endswith("#"):
                    cursor = cursor.append(part[:-1])
                elif part.endswith("."):
                    prefix = part[:-1]
                    raw_children = self._store._children.get(
                        cursor._canonical_path, set()
                    )
                    if prefix in raw_children:
                        cursor = cursor.at(prefix)._get_last_list_child_unlocked(
                            prefix=None
                        )
                    else:
                        cursor = cursor._get_last_list_child_unlocked(prefix=prefix)
                else:
                    cursor = cursor.at(part)

                if i == last_idx:
                    target_canon = cursor._canonical_path
                    break
            else:
                return

        self._store._write_canonical(target_canon, value, notify=notify)

    def _get_last_list_child_unlocked(
        self, prefix: Optional[str] = None
    ) -> "StoreNode":
        children = self._store._children.get(self._canonical_path)
        if not children:
            return self
        max_idx = -1
        last_key = None
        for k in children:
            idx = _extract_list_index(k, prefix)
            if idx > max_idx:
                max_idx = idx
                last_key = k
        if last_key:
            return self.at(last_key)
        return self

    def __iter__(self) -> Iterator[str]:
        return iter(self.children_keys())

    def __repr__(self) -> str:
        with self._store._lock:
            v = self._store._data.get(self._canonical_path)
        ref_str = (
            f" -> '{self._canonical_path}'"
            if self._path != self._canonical_path
            else ""
        )
        val_str = f": {v}" if v is not None else ""
        return f"<StoreNode '{self._path}'{ref_str}{val_str}>"


# ==============================================================================
# 3. ttStore (Thread-Safe Flat-Dict Tree & Named Singleton)
# ==============================================================================
class ttStore:
    """
    Pure Python, zero-dependency, thread-safe hierarchical data store.
    - ttStore("name"): returns a shared named singleton (Multiton).
    - ttStore(): returns a fresh anonymous store instance (e.g. ledger.formula).
    Supports lightweight consumer-owned watchers (ttStoreWatch / ttStoreCollector)
    with strict lock-free dispatch outside store._lock.
    """
    _tt_thread_safe = True
    _instances: Dict[str, "ttStore"] = {}
    _instances_lock = threading.Lock()

    def __new__(cls, name: Optional[str] = None):
        if name is None:
            instance = super().__new__(cls)
            instance._init_store_engine(name=None)
            return instance

        with cls._instances_lock:
            instance = cls._instances.get(name)
            if instance is None:
                instance = super().__new__(cls)
                instance._init_store_engine(name=name)
                cls._instances[name] = instance
            return instance

    def __init__(self, name: Optional[str] = None):
        # Initialization completed atomically in __new__
        pass

    @classmethod
    def get_instance(cls, name: str) -> Optional["ttStore"]:
        with cls._instances_lock:
            return cls._instances.get(name)

    @classmethod
    def get_all_names(cls) -> List[str]:
        with cls._instances_lock:
            return sorted(cls._instances.keys())

    @classmethod
    def reset_all(cls) -> None:
        with cls._instances_lock:
            cls._instances.clear()

    def _init_store_engine(self, name: Optional[str] = None):
        if getattr(self, "_store_engine_ready", False):
            return
        self.name = name
        self._lock = threading.RLock()
        self._data: Dict[str, Any] = {}
        self._known_paths: Set[str] = {""}
        self._children: Dict[str, Set[str]] = {"": set()}
        self._nodes: Dict[str, StoreNode] = {"": StoreNode(self, "", "")}
        self._referrals: Dict[str, str] = {}

        # Thin watcher registry (zero cost when _has_watchers is False)
        self._has_watchers: bool = False
        self._exact_watchers: Dict[str, List[Any]] = {}
        self._tree_watchers: Dict[str, List[Any]] = {}
        self._pick_watchers: List[Any] = []
        self._local = threading.local()

        self._store_engine_ready = True

    def at(self, path: str = "") -> StoreNode:
        clean = path.strip("/")
        with self._lock:
            node = self._nodes.get(clean)
            if node is None:
                canonical = (
                    self._resolve_alias_unlocked(clean)
                    if self._referrals
                    else clean
                )
                node = StoreNode(self, clean, canonical)
                self._nodes[clean] = node
            return node

    def pick(
        self, *subpaths: str, prefix: Optional[str] = None, **aliases: str
    ) -> PickSelection:
        return self._nodes[""].pick(*subpaths, prefix=prefix, **aliases)

    def get(self, path: str = "", default: Any = None) -> Any:
        clean = path.strip("/") if path else ""
        if clean == ".":
            clean = ""
        with self._lock:
            if self._referrals and clean:
                clean = self._resolve_alias_unlocked(clean)
            v = self._data.get(clean)
        return v if v is not None else default

    def set(
        self,
        path_or_data: Any,
        value: Any = _MISSING,
        notify: bool = True,
    ) -> StoreNode:
        root = self._nodes[""]
        if isinstance(path_or_data, str) and value is not _MISSING:
            clean = path_or_data.strip("/")
            if "#" not in clean and "." not in clean:
                with self._lock:
                    target = (
                        self._resolve_alias_unlocked(clean)
                        if self._referrals
                        else clean
                    )
                self._write_canonical(
                    target, value, notify=notify, only_existing=False
                )
                return root
        return root.set(path_or_data, value, notify=notify)

    def update(
        self,
        path_or_data: Any,
        value: Any = _MISSING,
        notify: bool = True,
    ) -> StoreNode:
        root = self._nodes[""]
        if isinstance(path_or_data, str) and value is not _MISSING:
            clean = path_or_data.strip("/")
            with self._lock:
                target = (
                    self._resolve_alias_unlocked(clean)
                    if self._referrals
                    else clean
                )
            self._write_canonical(
                target, value, notify=notify, only_existing=True
            )
            return root
        return root.update(path_or_data, value, notify=notify)

    def __getitem__(self, path: str) -> Any:
        return self.get(path, default=None)

    def __setitem__(self, path: str, value: Any):
        self.set(path, value, notify=True)

    def __delitem__(self, path: str):
        self.at(path).remove()

    def __contains__(self, path: str) -> bool:
        clean = path.strip("/")
        with self._lock:
            if self._referrals:
                clean = self._resolve_alias_unlocked(clean)
            return clean in self._known_paths

    # --- Thread-Local Atomic Grouping & Source Tagging ---

    def _ensure_local_state(self):
        if not hasattr(self._local, "batch_stack"):
            self._local.batch_stack = 0
            self._local.pending_events = []
            self._local.current_source = None
            self._local.group_notify = True

    @contextlib.contextmanager
    def group(self, source_id: Optional[str] = None, notify: bool = True):
        self._ensure_local_state()

        prev_src = self._local.current_source
        prev_notify = self._local.group_notify

        if source_id is not None:
            self._local.current_source = source_id
        self._local.group_notify = prev_notify and notify
        self._local.batch_stack += 1

        try:
            yield
        finally:
            self._local.batch_stack -= 1
            if self._local.batch_stack == 0 and self._local.group_notify:
                self._flush_pending()
            if source_id is not None:
                self._local.current_source = prev_src
            self._local.group_notify = prev_notify

    @contextlib.contextmanager
    def source(self, source_id: str):
        with self.group(source_id=source_id):
            yield

    # --- Thin Watcher Registration (Called by ttStoreWatch / ttStoreCollector) ---

    def _attach_watcher(
        self,
        watcher: Any,
        base_node: StoreNode,
        recursive: bool = False,
        pick_sel: Optional[PickSelection] = None,
    ) -> None:
        with self._lock:
            if pick_sel is not None:
                if watcher not in self._pick_watchers:
                    self._pick_watchers.append(watcher)
                for known_p in list(self._known_paths):
                    self._try_bind_pick_path_unlocked(watcher, known_p)
            elif recursive:
                routes = self._tree_watchers.setdefault(base_node._canonical_path, [])
                if watcher not in routes:
                    routes.append(watcher)
            else:
                routes = self._exact_watchers.setdefault(base_node._canonical_path, [])
                if watcher not in routes:
                    routes.append(watcher)
            self._has_watchers = True

    def _detach_watcher(self, watcher: Any) -> None:
        with self._lock:
            if watcher in self._pick_watchers:
                self._pick_watchers.remove(watcher)
            for route_dict in (self._exact_watchers, self._tree_watchers):
                for path_key in list(route_dict.keys()):
                    if watcher in route_dict[path_key]:
                        route_dict[path_key].remove(watcher)
                        if not route_dict[path_key]:
                            del route_dict[path_key]
            self._has_watchers = bool(
                self._exact_watchers or self._tree_watchers or self._pick_watchers
            )

    def _try_bind_pick_path_unlocked(self, watcher: Any, canonical_path: str) -> None:
        """Must be called while holding self._lock."""
        if not canonical_path:
            return
        ps = watcher.pick_sel
        base = watcher.base_node._canonical_path

        if ps._aliases:
            for rel_p in ps._aliases.values():
                target = f"{base}/{rel_p}" if base else rel_p
                if self._referrals:
                    target = self._resolve_alias_unlocked(target)
                if canonical_path == target:
                    routes = self._exact_watchers.setdefault(canonical_path, [])
                    if watcher not in routes:
                        routes.append(watcher)
            return

        prefix = f"{base}/" if base else ""
        if base and not canonical_path.startswith(prefix) and canonical_path != base:
            return

        rel = canonical_path[len(prefix):] if base else canonical_path

        if ps._prefix is not None:
            first_seg = rel.split("/", 1)[0]
            if not first_seg.startswith(f"{ps._prefix}#"):
                return

        matched = False
        for sp in ps._subpaths:
            if sp in ("*", "**"):
                matched = True
                break
            elif sp == ".":
                if canonical_path == base or rel == "":
                    matched = True
                    break
            elif sp.endswith("/*"):
                folder = sp[:-2].strip("/")
                if rel.startswith(f"{folder}/") or f"/{folder}/" in rel:
                    matched = True
                    break
            elif sp.endswith("/**"):
                folder = sp[:-3].strip("/")
                if (
                    not folder
                    or rel.startswith(f"{folder}/")
                    or f"/{folder}/" in f"/{rel}/"
                ):
                    matched = True
                    break
            else:
                if rel == sp or rel.endswith(f"/{sp}"):
                    matched = True
                    break

        if matched:
            routes = self._exact_watchers.setdefault(canonical_path, [])
            if watcher not in routes:
                routes.append(watcher)

    def _map_to_alias(self, canonical_event_path: str, base_node: StoreNode) -> str:
        if base_node._path == base_node._canonical_path:
            return canonical_event_path
        canon_base = base_node._canonical_path
        alias_base = base_node._path
        if canonical_event_path == canon_base:
            return alias_base
        prefix = f"{canon_base}/"
        if canonical_event_path.startswith(prefix):
            rel = canonical_event_path[len(prefix):]
            return f"{alias_base}/{rel}" if alias_base else rel
        return canonical_event_path

    # --- Internal Storage, Indexing & Lock-Free Dispatch ---

    def _write_canonical(
        self,
        canonical_path: str,
        value: Any,
        notify: bool = True,
        only_existing: bool = False,
    ):
        with self._lock:
            is_known = canonical_path in self._known_paths
            if only_existing and not is_known:
                return

            old_val = self._data.get(canonical_path)
            self._data[canonical_path] = value

            if not is_known:
                self._index_new_path_unlocked(canonical_path)

            has_watchers = self._has_watchers

        if notify and has_watchers:
            self._record_event(canonical_path, value, old_val)

    def _record_event(self, canonical_path: str, new_val: Any, old_val: Any):
        self._ensure_local_state()
        if not self._local.group_notify:
            return

        self._local.pending_events.append(
            (canonical_path, new_val, old_val, self._local.current_source)
        )
        if self._local.batch_stack == 0:
            self._flush_pending()

    def _flush_pending(self):
        if not getattr(self._local, "pending_events", None):
            return

        while self._local.pending_events:
            events = self._local.pending_events
            self._local.pending_events = []

            watcher_batches: Dict[Any, List[Tuple[str, Any, Any, Optional[str]]]] = {}
            watcher_order: List[Any] = []
            deleted_paths: Set[str] = set()

            with self._lock:
                if not self._has_watchers:
                    continue
                has_tree = bool(self._tree_watchers)

                for ev in events:
                    p = ev[0]
                    if ev[1] is None and p not in self._known_paths:
                        deleted_paths.add(p)

                    exact = self._exact_watchers.get(p)
                    if exact:
                        for w in exact:
                            if w not in watcher_batches:
                                watcher_batches[w] = [ev]
                                watcher_order.append(w)
                            else:
                                watcher_batches[w].append(ev)

                    if has_tree:
                        curr = p
                        while True:
                            tree = self._tree_watchers.get(curr)
                            if tree:
                                for w in tree:
                                    if w not in watcher_batches:
                                        watcher_batches[w] = [ev]
                                        watcher_order.append(w)
                                    else:
                                        watcher_batches[w].append(ev)
                            if not curr:
                                break
                            curr = curr.rsplit("/", 1)[0] if "/" in curr else ""

                # Prune dynamic pick-watcher exact bindings for deleted paths AFTER routing
                if deleted_paths and self._pick_watchers:
                    pick_set = set(self._pick_watchers)
                    for dp in deleted_paths:
                        if dp in self._exact_watchers:
                            remaining = [
                                w for w in self._exact_watchers[dp] if w not in pick_set
                            ]
                            if remaining:
                                self._exact_watchers[dp] = remaining
                            else:
                                del self._exact_watchers[dp]

            # Dispatch strictly OUTSIDE self._lock (deadlock-free lock order)
            for w in watcher_order:
                w._ingest_batch(watcher_batches[w])

    def _index_new_path_unlocked(self, path: str):
        """Must be called while holding self._lock."""
        curr = path
        added: List[str] = []

        while curr and curr not in self._known_paths:
            self._known_paths.add(curr)
            if "/" in curr:
                parent, child_key = curr.rsplit("/", 1)
            else:
                parent, child_key = "", curr

            ch_set = self._children.get(parent)
            if ch_set is None:
                ch_set = set()
                self._children[parent] = ch_set
            if child_key not in ch_set:
                ch_set.add(child_key)
                added.append(curr)
            curr = parent

        if self._pick_watchers:
            for full_p in reversed(added):
                for watcher in self._pick_watchers:
                    self._try_bind_pick_path_unlocked(watcher, full_p)

    def _register_referral(self, alias_path: str, target_path: str):
        clean_alias = alias_path.strip("/")
        clean_target = target_path.strip("/")
        if clean_alias == clean_target:
            return

        with self._lock:
            curr = clean_target
            visited = {clean_alias}
            while curr:
                if curr in visited:
                    raise ValueError(
                        f"Circular referral detected between '{alias_path}' and '{target_path}'"
                    )
                visited.add(curr)
                curr = self._referrals.get(curr)

            self._referrals[clean_alias] = clean_target
            self._index_new_path_unlocked(clean_alias)

            resolved_target = self._resolve_alias_unlocked(clean_target)
            alias_prefix = f"{clean_alias}/"
            for np, node in self._nodes.items():
                if np == clean_alias:
                    self._rebind_node_canonical_unlocked(node, resolved_target)
                elif np.startswith(alias_prefix):
                    rel = np[len(alias_prefix):]
                    self._rebind_node_canonical_unlocked(node, f"{resolved_target}/{rel}")

    def _rebind_node_canonical_unlocked(self, node: StoreNode, new_canonical: str):
        old_canonical = node._canonical_path
        if old_canonical == new_canonical:
            return
        node._canonical_path = new_canonical

        for route_dict in (self._exact_watchers, self._tree_watchers):
            if old_canonical in route_dict:
                moved = [w for w in route_dict[old_canonical] if w.base_node is node]
                for w in moved:
                    route_dict[old_canonical].remove(w)
                    route_dict.setdefault(new_canonical, []).append(w)
                if not route_dict[old_canonical]:
                    del route_dict[old_canonical]

    def _resolve_alias_unlocked(self, path: str) -> str:
        """Must be called while holding self._lock."""
        if not self._referrals or not path:
            return path
        visited = set()
        curr = path
        while True:
            matched = False
            check = curr
            while check:
                if check in self._referrals:
                    if check in visited:
                        raise ValueError(f"Circular referral detected at '{path}'")
                    visited.add(check)
                    target = self._referrals[check]
                    if check == curr:
                        curr = target
                    else:
                        curr = f"{target}/{curr[len(check) + 1:]}"
                    matched = True
                    break
                if "/" in check:
                    check = check.rsplit("/", 1)[0]
                else:
                    check = ""
            if not matched:
                return curr

    def _create_list_child(
        self, parent_node: StoreNode, prefix: Optional[str]
    ) -> StoreNode:
        canon = parent_node._canonical_path
        with self._lock:
            children = self._children.get(canon, set())
            max_idx = -1
            for k in children:
                idx = _extract_list_index(k, prefix)
                if idx > max_idx:
                    max_idx = idx
            new_key = f"{prefix}#{max_idx + 1}" if prefix else f"#{max_idx + 1}"
            new_canon = f"{canon}/{new_key}" if canon else new_key
            self._index_new_path_unlocked(new_canon)
            return parent_node.at(new_key)

    def _get_children_keys(self, canonical_path: str) -> List[str]:
        with self._lock:
            ch = self._children.get(canonical_path)
            if not ch:
                return []
            return sorted(ch, key=_natural_sort_key)

    def _remove_node_unlocked(self, node: StoreNode) -> List[Tuple[str, Any]]:
        """Must be called while holding self._lock. Returns list of (path, old_val) removed."""
        canon = node._canonical_path
        if not canon:
            removed = [(p, v) for p, v in self._data.items() if v is not None]
            self._data.clear()
            return removed

        if node._path in self._referrals:
            del self._referrals[node._path]
            return []

        prefix = f"{canon}/"
        to_delete = [
            p for p in self._known_paths if p == canon or p.startswith(prefix)
        ]

        removed_events: List[Tuple[str, Any]] = []
        for p in to_delete:
            old_val = self._data.pop(p, None)
            if old_val is not None:
                removed_events.append((p, old_val))
            self._known_paths.discard(p)
            self._children.pop(p, None)

        parent, child_key = canon.rsplit("/", 1) if "/" in canon else ("", canon)
        if parent in self._children:
            self._children[parent].discard(child_key)

        return removed_events

    def _remove_node(self, node: StoreNode) -> None:
        with self._lock:
            removed_events = self._remove_node_unlocked(node)
            has_watchers = self._has_watchers

        if has_watchers and removed_events:
            with self.group(notify=True):
                for p, old_val in removed_events:
                    self._record_event(p, None, old_val)

    def _pop_node(self, node: StoreNode, default: Any = None) -> Any:
        """Atomically reads and removes 'node' under a single lock acquisition."""
        with self._lock:
            val = self._data.get(node._canonical_path)
            result = val if val is not None else default
            removed_events = self._remove_node_unlocked(node)
            has_watchers = self._has_watchers

        if has_watchers and removed_events:
            with self.group(notify=True):
                for p, old_val in removed_events:
                    self._record_event(p, None, old_val)

        return result

    def _get_subtree_unlocked(
        self, canonical_base: str, alias_base: Optional[str] = None
    ) -> List[Tuple[str, Any]]:
        """Must be called while holding self._lock."""
        prefix = f"{canonical_base}/" if canonical_base else ""
        base_len = len(canonical_base) + 1 if canonical_base else 0

        results_map: Dict[str, Any] = {}

        if not canonical_base:
            for p, v in self._data.items():
                if v is not None:
                    results_map[p] = v
        else:
            for p, v in self._data.items():
                if v is not None and (p == canonical_base or p.startswith(prefix)):
                    rel = "" if p == canonical_base else p[base_len:]
                    results_map[rel] = v

        eff_alias = alias_base if alias_base is not None else canonical_base
        if self._referrals and eff_alias:
            alias_prefix = f"{eff_alias}/"
            for ref_alias in self._referrals:
                if ref_alias.startswith(alias_prefix):
                    rel_ref_prefix = ref_alias[len(alias_prefix):]
                    resolved_target = self._resolve_alias_unlocked(ref_alias)
                    target_prefix = f"{resolved_target}/"
                    for p, v in self._data.items():
                        if v is None:
                            continue
                        if p == resolved_target:
                            results_map[rel_ref_prefix] = v
                        elif p.startswith(target_prefix):
                            sub_k = p[len(target_prefix):]
                            results_map[f"{rel_ref_prefix}/{sub_k}"] = v

        sorted_keys = sorted(results_map.keys(), key=_natural_sort_key)
        return [(k, results_map[k]) for k in sorted_keys]

    def _get_subtree(
        self, alias_base: str, canonical_base: Optional[str] = None
    ) -> List[Tuple[str, Any]]:
        with self._lock:
            canon = (
                canonical_base
                if canonical_base is not None
                else (
                    self._resolve_alias_unlocked(alias_base)
                    if self._referrals
                    else alias_base
                )
            )
            return self._get_subtree_unlocked(canon, alias_base=alias_base)

    def dict(self, path: str = "") -> Dict[str, Any]:
        return self.at(path).dict()

    def dump(self, path: str = "") -> List[Tuple[str, Any]]:
        return self.at(path).dump()

    def dumps(self, path: str = "") -> str:
        return self.at(path).dumps()