import os

os.environ["EMR_DB"] = ":memory:"  # before any test imports emr.db: never the real database
