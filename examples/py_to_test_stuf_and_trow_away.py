class AccessDeniedDescriptor:
    """Deze klasse vervangt elk opgeschoond attribuut."""

    def __init__(self, attr_name, object_name):
        self.attr_name = attr_name
        self.object_name = object_name

    def _raise(self):
        raise RuntimeError(
            f"Accessing '{self.attr_name}' in finished liquid '{self.object_name}'"
        )

    def __get__(self, instance, owner):
        self._raise()

    def __set__(self, instance, value):
        self._raise()

    # Deze methodes vangen ook pogingen tot 'data['test']' op
    def __getitem__(self, key):
        self._raise()

    def __setitem__(self, key, value):
        self._raise()


class Nutshell:
    def __init__(self, id, name, parent_callback):
        self.__dict__['_id'] = id
        self.__dict__['_name'] = name
        self.__dict__['_parent_callback'] = parent_callback

    def __getattribute__(self, name):
        # Sta interne toegang toe
        if name in ['id', 'name', '_parent_callback', '__dict__', '_id', '_name']:
            return super().__getattribute__(name)

        # Geef de descriptor terug die direct een fout werpt bij benadering
        return AccessDeniedDescriptor(name, self._name)

    def __setattr__(self, name, value):
        # Vang alle schrijf-pogingen direct af
        raise RuntimeError(f"Accessing '{name}' in finished liquid '{self._name}'")


class Child:
    def __init__(self, id, name, data, parent_callback):
        self.id = id
        self.name = name
        self.data = data
        self.parent_callback = parent_callback

    def detach(self):
        name = self.name
        cb = self.parent_callback

        # Ruim geheugen op
        self.__dict__.clear()

        # Herstel minimale staat
        self.__dict__['_id'] = -1
        self.__dict__['_name'] = name
        self.__dict__['_parent_callback'] = cb

        # Transformeer
        self.__class__ = Nutshell


# --- TEST ---
worker = Child(1, "Worker_01", {"secret": "data"}, print)
worker.detach()

# Test benadering
try:
    print(worker.data)
except RuntimeError as e:
    print(e)

# Test assignment (worker.data['test'] = 1)
try:
    worker.data['test'] = 1
except RuntimeError as e:
    print(e)

worker.data['test'] = 1