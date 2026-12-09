"""Small ACE-specific compatibility boundary; no model imports at module load."""
import inspect
from pathlib import Path
import sys


def bind_repository(path, previous=None):
    """Use one checkout per process; imported modules cannot be hot-swapped."""
    repo = Path(path).expanduser().resolve()
    package = repo / 'acestep'
    if not package.is_dir():
        raise ValueError('ACE-Step source directory not found')
    if previous is not None and repo != Path(previous):
        raise RuntimeError('ACE-Step repository changed; restart the worker')
    loaded = sys.modules.get('acestep')
    if loaded is not None:
        origin = getattr(loaded, '__file__', None)
        roots = list(getattr(loaded, '__path__', ()))
        if origin:
            roots.append(str(Path(origin).parent))
        if not roots or any(Path(root).resolve() != package.resolve() for root in roots):
            raise RuntimeError('ACE-Step is already imported from another checkout; restart the worker')
    resolved = str(repo)
    if not sys.path or sys.path[0] != resolved:
        if resolved in sys.path:
            sys.path.remove(resolved)
        sys.path.insert(0, resolved)
    return resolved


def supported_call(fn, kwargs, warn, required=()):
    sig = inspect.signature(fn)
    if any(p.kind == p.VAR_KEYWORD for p in sig.parameters.values()):
        return fn(**kwargs)
    omitted = set(kwargs) - set(sig.parameters)
    if omitted & set(required):
        raise RuntimeError('Unsupported required ACE parameters: ' + ', '.join(sorted(omitted & set(required))))
    if omitted:
        warn('Unsupported optional ACE parameters: ' + ', '.join(sorted(omitted)))
    return fn(**{k: v for k, v in kwargs.items() if k in sig.parameters})


def checked(result):
    if not result.success:
        raise RuntimeError(str(getattr(result, 'error', None) or getattr(result, 'status_message', None) or 'ACE operation failed'))
    return result


def init_checked(result, kind):
    if isinstance(result, tuple) and len(result) >= 2:
        if not result[1]:
            raise RuntimeError(f'{kind}: {result[0]}')
    elif result is False:
        raise RuntimeError(f'{kind} initialization failed')


