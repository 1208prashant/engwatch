"""Run once using a schema owner, NOT the live service role."""

import os
from .store import Store

if __name__ == "__main__":
    store = Store(os.environ["DATABASE_URL"])
    store.init()
    store.engine.dispose()
