import contextlib
import os
import tempfile


@contextlib.contextmanager
def materialize_field_file(field_file, suffix='.jpg'):
    """
    Yields a local filesystem path for a Django FieldFile/ImageField.
    If the configured storage backend supports `.path` and the file exists locally,
    yields it directly; otherwise streams the file from remote storage (e.g. S3/R2)
    into a temporary file and removes it on exit.
    """
    if not field_file:
        yield None
        return

    local_path = None
    try:
        candidate = field_file.path
        if candidate and os.path.exists(candidate):
            local_path = candidate
    except (NotImplementedError, Exception):
        local_path = None

    if local_path:
        yield local_path
        return

    ext = os.path.splitext(getattr(field_file, 'name', '') or '')[1] or suffix
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=ext)
    try:
        field_file.open('rb')
        try:
            for chunk in field_file.chunks() if hasattr(field_file, 'chunks') else iter(lambda: field_file.read(8192), b''):
                tmp.write(chunk)
        finally:
            field_file.close()
        tmp.close()
        yield tmp.name
    finally:
        if os.path.exists(tmp.name):
            try:
                os.unlink(tmp.name)
            except OSError:
                pass
