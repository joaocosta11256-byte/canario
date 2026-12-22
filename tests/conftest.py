import threading

import pytest
from fake_ollama import FakeOllama


@pytest.fixture
def ollama():
    with FakeOllama() as server:
        # The default poll interval makes every test wait half a second to shut down.
        threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
        yield server
        server.shutdown()
