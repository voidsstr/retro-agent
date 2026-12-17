"""Build a World for one map including its static .lwo/.ase models."""
import os
import sys

import numpy as np

from mapparse import ent_transform
from models import ModelLib
from world import World, MatTable, PASS
from mtr import load_materials, default_roots

SKIP_MODEL_CLASSES = ('trigger_', 'func_emitter', 'func_fx', 'func_smoke', 'speaker',
                      'item_', 'ammo_', 'weapon_', 'monster_', 'char_', 'env_ragdoll',
                      'moveable_', 'info_', 'ai_', 'path_', 'target_')

_MATS = None
_LIB = None


def get_mats(base):
    global _MATS
    if _MATS is None:
        _MATS, _ = load_materials(default_roots(base))
    return _MATS


def get_lib(base):
    global _LIB
    if _LIB is None:
        _LIB = ModelLib(os.path.join(base, 'pak002'))
    return _LIB


class _Pre:
    """Collect model triangles before the World exists (materials need a shared table)."""


def build(base, mapname, with_models=True, verbose=True):
    mats = get_mats(base)
    # first pass: parse the map through World, but we need the models list built with the
    # same MatTable -> build the world twice is wasteful; instead build World without models,
    # then rebuild its arrays with the models appended.
    w = World(base, mapname, mats=mats, models=None, verbose=False)
    if not with_models:
        return w, {}
    lib = get_lib(base)
    T_all, mids, flags, src = [], [], [], []
    stats = {'models_loaded': 0, 'model_tris': 0, 'missing': [], 'errors': [], 'hidden_skipped': 0,
             'skipped_classes': {}}
    for e in w.ents:
        model = e.kv.get('model', '')
        low = model.lower()
        if not (low.endswith('.lwo') or low.endswith('.ase')):
            continue
        cls = e.kv.get('classname', '')
        if any(cls.startswith(p) for p in SKIP_MODEL_CLASSES):
            stats['skipped_classes'][cls] = stats['skipped_classes'].get(cls, 0) + 1
            continue
        if e.kv.get('hide', '0') not in ('0', ''):
            stats['hidden_skipped'] += 1
            continue
        res = lib.get(model)
        if res is None:
            stats['missing'].append(model)
            continue
        if isinstance(res[0], str):
            stats['errors'].append((model, res[1]))
            continue
        T, names = res
        if len(T) == 0:
            continue
        o, M = ent_transform(e)
        Tw = T @ M.T + o
        ids = [w.mt.get(n) for n in names]
        # doors: treated as open for the walk flood; "noclipmodel" "1" / "solid" "0": the game
        # builds no collision model for this entity (the player walks on clip brushes instead)
        nocol = (cls.startswith('func_door') or e.kv.get('noclipmodel', '0') not in ('0', '')
                 or e.kv.get('solid', '1') in ('0',))
        if nocol:
            stats['noclip_models'] = stats.get('noclip_models', 0) + 1
        fl = [(int(w.mt.cls[i] != PASS)) | (0 if nocol else int(w.mt.psolid[i]) * 2) for i in ids]
        T_all.append(Tw)
        mids.extend(ids)
        flags.extend(fl)
        src.extend([e.idx] * len(T))
        stats['models_loaded'] += 1
        stats['model_tris'] += len(T)
    models = [(np.concatenate(T_all), mids, flags, src)] if T_all else None
    # rebuild with the same material table so ids stay valid
    w2 = World.__new__(World)
    w2.base, w2.mapname, w2.mt, w2.ents = w.base, w.mapname, w.mt, w.ents
    w2._build(models, verbose)
    return w2, stats
