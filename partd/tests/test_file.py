from partd.file import File

import shutil
import os
import errno

import pytest


def test_partd():
    with File() as p:
        p.append({'x': b'Hello', 'y': b'abc'})
        p.append({'x': b'World!', 'y': b'def'})
        assert os.path.exists(p.filename('x'))
        assert os.path.exists(p.filename('y'))

        result = p.get(['y', 'x'])
        assert result == [b'abcdef', b'HelloWorld!']

        assert p.get('z') == b''

        with p.lock:  # uh oh, possible deadlock
            result = p.get(['x'], lock=False)

    assert not os.path.exists(p.path)


def test_key_tuple():
    with File() as p:
        p.append({('a', 'b'): b'123'})
        assert os.path.exists(p.filename(('a', 'b')))


def test_iset():
    with File() as p:
        p.iset('x', b'123')
        assert 'x' in p._iset_seen
        assert 'y' not in p._iset_seen
        p.iset('x', b'123')
        p.iset('x', b'123')
        assert p.get('x') == b'123'


def test_nested_get():
    with File() as p:
        p.append({'x': b'1', 'y': b'2', 'z': b'3'})
        assert p.get(['x', ['y', 'z']]) == [b'1', [b'2', b'3']]


def test_drop():
    with File() as p:
        p.append({'x': b'123'})
        p.iset('y', b'abc')
        assert p.get('x') == b'123'
        assert p.get('y') == b'abc'

        p.drop()
        assert p.get('x') == b''
        assert p.get('y') == b''

        p.append({'x': b'123'})
        p.iset('y', b'def')
        assert p.get('x') == b'123'
        assert p.get('y') == b'def'


def test_del():
    f = File()

    assert f.path
    assert os.path.exists(f.path)

    f.__del__()
    assert not os.path.exists(f.path)

    with File('Foo') as p:
        p.__del__()
        assert os.path.exists(p.path)


def test_specify_dirname():
    with File(dir=os.getcwd()) as f:
        assert os.getcwd() in f.path


@pytest.mark.parametrize('error', [PermissionError(errno.EACCES, 'read denied'),
                                   OSError(errno.EIO, 'read failed')])
def test_get_propagates_storage_errors(tmp_path, monkeypatch, error):
    with File(tmp_path / 'store') as store:
        store.append({'x': b'data'})
        assert store.get('missing') == b''
        real_open = open

        def failing_open(path, mode):
            if path == store.filename('x') and mode == 'rb':
                raise error
            return real_open(path, mode)

        with monkeypatch.context() as patch:
            patch.setattr('partd.file.open', failing_open, raising=False)
            with pytest.raises(type(error), match=error.strerror):
                store.get(['missing', 'x'])
        # Unwinding a read error must release the store lock.
        assert store.get('x') == b'data'
