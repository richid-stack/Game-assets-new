"""Source handlers. Each module exposes ``run(ctx)``; sources.yml picks one with ``type:``."""
from importlib import import_module

TYPES = {
    "polyhaven": "polyhaven",
    "ambientcg": "ambientcg",
    "kenney": "kenney",
    "makehuman": "makehuman",
    "github_release": "github_release",
    "git_repo": "git_repo",
    "sketchfab": "sketchfab",
    "freesound": "freesound",
    "url_list": "url_list",
    "local_files": "url_list",
}


def get_handler(type_name: str):
    if type_name not in TYPES:
        raise KeyError(f"unknown source type {type_name!r}; known: {', '.join(sorted(TYPES))}")
    module = import_module(f"assetlib.handlers.{TYPES[type_name]}")
    return module.run_local if type_name == "local_files" else module.run
