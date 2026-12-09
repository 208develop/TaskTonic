# ttStoreProcessor.py
from typing import Any, Callable, Optional, Union

from .internals.ttStore import PickSelection, StoreNode
from .ttParcel import ttStoreParcel
from .ttStoreDrops import ttStoreCollector, ttStoreWatch, ttTrigger
from .ttTonic import ttTonic


class ttStoreProcessor(ttTonic):
    """
    Base Tonic for Store-to-Store data processing.
    - Subclass pattern: create ttStoreWatch/ttStoreCollector in ttse__on_start()
      and write outputs via self.write_store(dst_node, value).
    - One-liner pattern: ttStoreProcessor(source=node_or_pick, target=dst_node_or_path, func=fn)
    Automatically tags outgoing writes with self.name as source to prevent feedback loops.
    """

    def __init__(
            self,
            source: Union[StoreNode, PickSelection, None] = None,
            target: Union[StoreNode, str, None] = None,
            func: Optional[Callable[[ttStoreParcel], Any]] = None,
            name: Optional[str] = None,
            catalyst: Any = None,
            crucial: bool = False,
            mode: str = "immediate",
            **drop_kwargs: Any,
    ):
        self._proc_source = source
        self._proc_target = target
        self._proc_func = func
        self._proc_mode = mode
        self._proc_drop_kwargs = dict(drop_kwargs)
        self._proc_drop = None
        super().__init__(name=name, catalyst=catalyst, crucial=crucial)

    def ttse__on_start(self):
        if getattr(self, "_proc_source", None) is None or getattr(self, "_proc_func", None) is None:
            return

        if isinstance(self._proc_source, PickSelection):
            store = self._proc_source._parent_node._store
        else:
            store = self._proc_source._store

        if isinstance(self._proc_target, str):
            self._proc_target = store.at(self._proc_target)

        collector_keys = (
            "interval",
            "batch_size",
            "max_wait",
            "maxlen",
            "drain",
            "high_watermark",
            "only_if_changed",
            "filter_ingest",
        )
        needs_collector = (
            self._proc_mode in ("periodic", "throttle", "debounce", "batch")
            or any(k in self._proc_drop_kwargs for k in collector_keys)
        )

        drop_kwargs = dict(self._proc_drop_kwargs)
        drop_kwargs.setdefault("ignore_source", self.name)

        if needs_collector:
            self._proc_drop = ttStoreCollector(
                self._proc_source,
                on_trigger=self.ttse__on_proc_input,
                mode=self._proc_mode,
                **drop_kwargs,
            )
        else:
            self._proc_drop = ttStoreWatch(
                self._proc_source,
                on_trigger=self.ttse__on_proc_input,
                mode=self._proc_mode,
                **drop_kwargs,
            )

    def ttse__on_proc_input(self, parcel: ttStoreParcel):
        if self._proc_func is None or self._proc_target is None:
            return

        result = self._proc_func(parcel)
        if result is not None and result is not ttTrigger.SKIP:
            self.write_store(self._proc_target, result)

    def write_store(self, target_node: StoreNode, value: Any, notify: bool = True):
        """Writes to target_node tagged with self.name as source to prevent self-loops."""
        with target_node._store.source(self.name):
            target_node.set(value, notify=notify)