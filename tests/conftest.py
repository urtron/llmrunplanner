import shutil

import pytest

from llmrunplanner.config import KNOWLEDGE_BASE_DIR, load_settings
from llmrunplanner.storage.sqlite import connect
from llmrunplanner.validator import load_rules


@pytest.fixture
def conn(tmp_path):
    c = connect(tmp_path / "t.sqlite")
    yield c
    c.close()


@pytest.fixture(scope="session")
def real_db(tmp_path_factory):
    src = load_settings().db_path
    if not src.exists():
        pytest.skip("Brak lokalnej bazy z danymi autora.")
    dst_dir = tmp_path_factory.mktemp("realdb")
    dst = dst_dir / src.name
    for suffix in ("", "-wal", "-shm"):
        part = src.with_name(src.name + suffix)
        if part.exists():
            shutil.copy2(part, dst_dir / (src.name + suffix))
    c = connect(dst)
    try:
        yield c
    finally:
        c.close()
        shutil.rmtree(dst_dir, ignore_errors=True)


@pytest.fixture(scope="session")
def rules():
    return load_rules(KNOWLEDGE_BASE_DIR / "rules.yaml")
