"""Read versioned dashboard YAML, resolving HA's relative !include directives."""
from pathlib import Path
import yaml


def load_dashboard(path):
    path = Path(path)

    class Loader(yaml.SafeLoader):
        pass

    def include(loader, node):
        return load_dashboard(path.parent / loader.construct_scalar(node))

    Loader.add_constructor('!include', include)
    return yaml.load(path.read_text(), Loader=Loader)
